"""
File processing service for manual data ingestion.
Handles CSV, Excel, and PDF uploads from Alora and other EHRs.
"""
import io
import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

logger = logging.getLogger(__name__)


@dataclass
class VisitRecord:
    """
    Normalized visit/service record extracted from uploaded files.
    Represents a single patient visit or service encounter.
    """
    patient_first_name: str = ""
    patient_last_name: str = ""
    patient_dob: Optional[date] = None
    patient_mrn: Optional[str] = None
    patient_mbi: Optional[str] = None
    visit_date: Optional[date] = None
    visit_type: str = ""  # SN (skilled nursing), PT, OT, ST, HHA
    provider_name: Optional[str] = None
    provider_npi: Optional[str] = None
    duration_minutes: Optional[int] = None
    diagnosis_codes: List[str] = field(default_factory=list)
    notes: Optional[str] = None
    payer_id: Optional[str] = None
    payer_name: Optional[str] = None
    episode_start: Optional[date] = None
    episode_end: Optional[date] = None
    raw_row: Optional[Dict[str, Any]] = None


class FileProcessor:
    """
    Processes uploaded clinical data files and normalizes them
    to the ARIA internal VisitRecord format for ingestion pipeline.
    """

    # Alora export column name variations (case-insensitive)
    ALORA_COLUMN_MAPS = {
        "patient_first": ["first_name", "firstname", "patient_first", "fname", "first"],
        "patient_last": ["last_name", "lastname", "patient_last", "lname", "last", "surname"],
        "patient_dob": ["dob", "date_of_birth", "birth_date", "birthdate", "patient_dob"],
        "patient_mrn": ["mrn", "medical_record_number", "patient_id", "chart_number"],
        "patient_mbi": ["mbi", "medicare_beneficiary_id", "medicare_id", "hic_number"],
        "visit_date": ["visit_date", "service_date", "date_of_service", "dos", "service_dt"],
        "visit_type": ["visit_type", "service_type", "discipline", "discipline_type"],
        "provider_name": ["clinician", "provider", "nurse", "therapist", "staff_name"],
        "provider_npi": ["npi", "provider_npi", "clinician_npi"],
        "duration": ["duration", "visit_duration", "minutes", "time", "visit_time"],
        "diagnosis": ["diagnosis", "dx", "icd10", "icd_code", "diagnosis_code"],
        "notes": ["notes", "visit_notes", "clinical_notes", "soap_notes", "narrative"],
        "payer": ["payer", "insurance", "payer_name", "insurance_name"],
        "payer_id": ["payer_id", "payer_code", "insurance_id", "plan_id"],
    }

    def process_csv(self, file_content: bytes, filename: str = "") -> Tuple[List[VisitRecord], List[Dict]]:
        """
        Process a CSV export from Alora or other EHR system.

        Args:
            file_content: Raw CSV file bytes
            filename: Original filename (for format detection hints)

        Returns:
            Tuple of (normalized VisitRecord list, validation_errors list)
        """
        try:
            df = pd.read_csv(
                io.BytesIO(file_content),
                encoding="utf-8",
                on_bad_lines="warn",
                dtype=str,  # Read all as strings initially
            )
        except UnicodeDecodeError:
            df = pd.read_csv(
                io.BytesIO(file_content),
                encoding="latin-1",
                on_bad_lines="warn",
                dtype=str,
            )

        logger.info("CSV loaded: %d rows, %d columns", len(df), len(df.columns))
        return self._process_dataframe(df)

    def process_excel(self, file_content: bytes, sheet_name: Optional[str] = None) -> Tuple[List[VisitRecord], List[Dict]]:
        """
        Process an Excel file (.xlsx or .xls).
        Tries to auto-detect the correct sheet for visit data.

        Args:
            file_content: Raw Excel file bytes
            sheet_name: Specific sheet name to read (None for auto-detection)

        Returns:
            Tuple of (normalized VisitRecord list, validation_errors list)
        """
        xls = pd.ExcelFile(io.BytesIO(file_content))
        sheet_names = xls.sheet_names

        target_sheet = sheet_name
        if not target_sheet:
            # Auto-detect visit data sheet by checking sheet names
            for name in sheet_names:
                if any(kw in name.lower() for kw in ["visit", "service", "encounter", "patient", "data"]):
                    target_sheet = name
                    break
            if not target_sheet:
                target_sheet = sheet_names[0]

        df = pd.read_excel(io.BytesIO(file_content), sheet_name=target_sheet, dtype=str)
        logger.info("Excel sheet '%s' loaded: %d rows, %d columns", target_sheet, len(df), len(df.columns))
        return self._process_dataframe(df)

    def process_pdf(self, file_content: bytes) -> Tuple[List[VisitRecord], List[Dict]]:
        """
        Extract text from PDF clinical notes and create minimal VisitRecord entries.
        PDFs are primarily used for clinical note storage; structured data extraction
        is handled by the NLP pipeline after ingestion.

        Args:
            file_content: Raw PDF file bytes

        Returns:
            Tuple of (VisitRecord list with extracted text, validation_errors list)
        """
        try:
            import pdfplumber
        except ImportError:
            logger.error("pdfplumber not installed, cannot process PDF")
            return [], [{"error": "pdfplumber not installed", "row": 0}]

        records = []
        errors = []

        with pdfplumber.open(io.BytesIO(file_content)) as pdf:
            for page_num, page in enumerate(pdf.pages):
                text = page.extract_text() or ""
                if len(text.strip()) < 50:
                    continue

                record = VisitRecord(
                    notes=text,
                    visit_type="clinical_note",
                    raw_row={"page": page_num + 1, "text_length": len(text)},
                )

                # Try to extract patient name from common patterns
                name_match = re.search(
                    r"patient\s*name[:\s]+([A-Za-z]+)[,\s]+([A-Za-z]+)",
                    text,
                    re.IGNORECASE,
                )
                if name_match:
                    record.patient_last_name = name_match.group(1)
                    record.patient_first_name = name_match.group(2)

                # Try to extract date
                date_match = re.search(
                    r"(?:visit|service|date)[:\s]+(\d{1,2}/\d{1,2}/\d{2,4})",
                    text,
                    re.IGNORECASE,
                )
                if date_match:
                    try:
                        record.visit_date = datetime.strptime(
                            date_match.group(1), "%m/%d/%Y"
                        ).date()
                    except ValueError:
                        pass

                records.append(record)

        logger.info("PDF processed: %d pages extracted", len(records))
        return records, errors

    def _process_dataframe(self, df: pd.DataFrame) -> Tuple[List[VisitRecord], List[Dict]]:
        """
        Convert a pandas DataFrame to normalized VisitRecord objects.

        Args:
            df: Input DataFrame with clinical data

        Returns:
            Tuple of (VisitRecord list, validation_errors list)
        """
        # Build column mapping
        col_map = self._detect_column_mapping(df.columns.tolist())
        records = []
        errors = []

        for idx, row in df.iterrows():
            row_dict = row.to_dict()
            try:
                record = self._row_to_visit_record(row_dict, col_map, int(str(idx)))
                if record:
                    records.append(record)
            except Exception as e:
                errors.append({
                    "row": int(str(idx)) + 2,  # +2 for header and 0-index
                    "error": str(e),
                    "data": {k: str(v)[:100] for k, v in row_dict.items()},
                })

        logger.info(
            "DataFrame processed: %d records, %d errors",
            len(records),
            len(errors),
        )
        return records, errors

    def _detect_column_mapping(self, columns: List[str]) -> Dict[str, str]:
        """
        Auto-detect column mapping by matching column names to known patterns.

        Args:
            columns: List of column names from the file

        Returns:
            Dict mapping internal field names to actual column names
        """
        normalized_cols = {col.lower().strip().replace(" ", "_"): col for col in columns}
        mapping: Dict[str, str] = {}

        for field_name, variants in self.ALORA_COLUMN_MAPS.items():
            for variant in variants:
                if variant in normalized_cols:
                    mapping[field_name] = normalized_cols[variant]
                    break

        if not mapping:
            logger.warning("Could not detect any standard column names in file")

        return mapping

    def _row_to_visit_record(
        self,
        row: Dict[str, Any],
        col_map: Dict[str, str],
        row_idx: int,
    ) -> Optional[VisitRecord]:
        """
        Convert a single DataFrame row to a VisitRecord.

        Args:
            row: Row dict from DataFrame
            col_map: Column name mapping
            row_idx: Row index for error reporting

        Returns:
            VisitRecord if row has minimum required data, None otherwise
        """
        def get(field: str, default: Any = None) -> Any:
            col = col_map.get(field)
            if not col:
                return default
            val = row.get(col)
            if pd.isna(val) if hasattr(pd, "isna") else val is None:
                return default
            return str(val).strip() if val else default

        first_name = get("patient_first", "")
        last_name = get("patient_last", "")

        # Require at least some patient identifier
        if not first_name and not last_name and not get("patient_mrn") and not get("patient_mbi"):
            return None

        # Parse date of birth
        dob = None
        dob_str = get("patient_dob")
        if dob_str:
            for fmt in ["%m/%d/%Y", "%Y-%m-%d", "%m-%d-%Y", "%m/%d/%y"]:
                try:
                    dob = datetime.strptime(dob_str, fmt).date()
                    break
                except ValueError:
                    continue

        # Parse visit date
        visit_date = None
        visit_date_str = get("visit_date")
        if visit_date_str:
            for fmt in ["%m/%d/%Y", "%Y-%m-%d", "%m-%d-%Y", "%m/%d/%y"]:
                try:
                    visit_date = datetime.strptime(visit_date_str, fmt).date()
                    break
                except ValueError:
                    continue

        # Parse duration
        duration = None
        duration_str = get("duration")
        if duration_str:
            try:
                duration = int(float(duration_str))
            except (ValueError, TypeError):
                pass

        # Parse diagnosis codes (may be comma-separated)
        diagnosis_codes = []
        diag_str = get("diagnosis", "")
        if diag_str:
            codes = re.findall(r"[A-Z]\d{2}(?:\.\d+)?", diag_str.upper())
            diagnosis_codes = codes

        return VisitRecord(
            patient_first_name=first_name,
            patient_last_name=last_name,
            patient_dob=dob,
            patient_mrn=get("patient_mrn"),
            patient_mbi=get("patient_mbi"),
            visit_date=visit_date,
            visit_type=get("visit_type", ""),
            provider_name=get("provider_name"),
            provider_npi=get("provider_npi"),
            duration_minutes=duration,
            diagnosis_codes=diagnosis_codes,
            notes=get("notes"),
            payer_id=get("payer_id"),
            payer_name=get("payer"),
            raw_row=row,
        )

    def normalize_to_internal_format(self, records: List[VisitRecord]) -> List[Dict[str, Any]]:
        """
        Convert VisitRecord list to the internal JSON format expected by the database.

        Args:
            records: List of VisitRecord objects

        Returns:
            List of normalized dicts ready for database insertion
        """
        return [
            {
                "patient": {
                    "first_name": r.patient_first_name,
                    "last_name": r.patient_last_name,
                    "dob": r.patient_dob.isoformat() if r.patient_dob else None,
                    "mrn": r.patient_mrn,
                    "mbi": r.patient_mbi,
                },
                "visit": {
                    "date": r.visit_date.isoformat() if r.visit_date else None,
                    "type": r.visit_type,
                    "duration_minutes": r.duration_minutes,
                    "provider_name": r.provider_name,
                    "provider_npi": r.provider_npi,
                },
                "clinical": {
                    "diagnosis_codes": r.diagnosis_codes,
                    "notes": r.notes,
                    "episode_start": r.episode_start.isoformat() if r.episode_start else None,
                    "episode_end": r.episode_end.isoformat() if r.episode_end else None,
                },
                "payer": {
                    "payer_id": r.payer_id,
                    "payer_name": r.payer_name,
                },
            }
            for r in records
        ]
