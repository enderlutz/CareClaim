"""
FHIR R4 client using fhirclient with SMART on FHIR OAuth2 authentication.
Supports pulling patients, encounters, clinical documents, conditions, and procedures.
"""
import logging
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional
from uuid import UUID

import httpx
from fhirclient import client as fhir_client
from fhirclient.models import (
    condition,
    documentreference,
    encounter,
    patient,
    procedure,
)

logger = logging.getLogger(__name__)


class FHIRClient:
    """
    FHIR R4 client with SMART on FHIR backend services authentication.
    Handles token refresh and paginated resource fetching.
    """

    def __init__(self, fhir_base_url: str, client_id: str, client_secret: str, token_url: str):
        """
        Initialize FHIR client.

        Args:
            fhir_base_url: Base URL of the FHIR R4 server (e.g., https://ehr.example.com/fhir/r4)
            client_id: OAuth2 client ID for SMART on FHIR
            client_secret: OAuth2 client secret
            token_url: OAuth2 token endpoint URL
        """
        self.fhir_base_url = fhir_base_url.rstrip("/")
        self.client_id = client_id
        self.client_secret = client_secret
        self.token_url = token_url
        self._access_token: Optional[str] = None
        self._token_expires_at: Optional[datetime] = None

        self.settings = {
            "app_id": client_id,
            "api_base": fhir_base_url,
        }

    async def _get_access_token(self) -> str:
        """
        Obtain or refresh OAuth2 access token using client credentials grant.
        Caches token until 60 seconds before expiry.
        """
        if (
            self._access_token
            and self._token_expires_at
            and datetime.utcnow() < self._token_expires_at - timedelta(seconds=60)
        ):
            return self._access_token

        async with httpx.AsyncClient() as http_client:
            response = await http_client.post(
                self.token_url,
                data={
                    "grant_type": "client_credentials",
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "scope": "system/*.read",
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
                timeout=30.0,
            )
            response.raise_for_status()
            token_data = response.json()

        self._access_token = token_data["access_token"]
        expires_in = token_data.get("expires_in", 3600)
        self._token_expires_at = datetime.utcnow() + timedelta(seconds=expires_in)

        logger.info("FHIR OAuth2 token obtained, expires in %d seconds", expires_in)
        return self._access_token

    async def _fhir_get(self, path: str, params: Optional[Dict] = None) -> Dict[str, Any]:
        """
        Make an authenticated GET request to the FHIR server.

        Args:
            path: Resource path (e.g., /Patient or /Encounter?patient=123)
            params: Optional query parameters dict

        Returns:
            Parsed JSON response as dict
        """
        token = await self._get_access_token()
        url = f"{self.fhir_base_url}/{path.lstrip('/')}"

        async with httpx.AsyncClient(timeout=60.0) as http_client:
            response = await http_client.get(
                url,
                params=params,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/fhir+json",
                },
            )
            response.raise_for_status()
            return response.json()

    async def _fetch_all_pages(self, path: str, params: Optional[Dict] = None) -> List[Dict]:
        """
        Fetch all pages of a FHIR Bundle by following 'next' links.

        Args:
            path: FHIR resource path
            params: Query parameters

        Returns:
            List of all resource entries across all pages
        """
        all_resources = []
        bundle = await self._fhir_get(path, params)

        while bundle:
            entries = bundle.get("entry", [])
            all_resources.extend([e.get("resource", {}) for e in entries if "resource" in e])

            # Find next page link
            next_url = None
            for link in bundle.get("link", []):
                if link.get("relation") == "next":
                    next_url = link.get("url")
                    break

            if not next_url:
                break

            # Fetch next page (absolute URL)
            token = await self._get_access_token()
            async with httpx.AsyncClient(timeout=60.0) as http_client:
                response = await http_client.get(
                    next_url,
                    headers={
                        "Authorization": f"Bearer {token}",
                        "Accept": "application/fhir+json",
                    },
                )
                response.raise_for_status()
                bundle = response.json()

        return all_resources

    async def pull_patients(
        self,
        last_updated_since: Optional[datetime] = None,
        count: int = 100,
    ) -> List[Dict[str, Any]]:
        """
        Pull Patient resources from the FHIR server.

        Args:
            last_updated_since: Only fetch patients modified after this datetime
            count: Page size for FHIR queries

        Returns:
            List of Patient resource dicts
        """
        params: Dict[str, Any] = {"_count": count}
        if last_updated_since:
            params["_lastUpdated"] = f"gt{last_updated_since.strftime('%Y-%m-%dT%H:%M:%SZ')}"

        logger.info("Fetching FHIR patients from %s", self.fhir_base_url)
        patients = await self._fetch_all_pages("Patient", params)
        logger.info("Fetched %d patients", len(patients))
        return patients

    async def pull_encounters(
        self,
        patient_id: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        service_type: str = "homehealth",
    ) -> List[Dict[str, Any]]:
        """
        Pull Encounter resources — filters for home health encounter types.

        Args:
            patient_id: Scope to specific patient FHIR ID
            date_from: Start of date range
            date_to: End of date range
            service_type: FHIR encounter service type code

        Returns:
            List of Encounter resource dicts
        """
        params: Dict[str, Any] = {
            "_count": 50,
            "class": "HH",  # Home health encounter class
        }
        if patient_id:
            params["patient"] = patient_id
        if date_from:
            params["date"] = f"ge{date_from.strftime('%Y-%m-%d')}"
        if date_to:
            params["date"] = [params.get("date", ""), f"le{date_to.strftime('%Y-%m-%d')}"]

        encounters = await self._fetch_all_pages("Encounter", params)
        logger.info("Fetched %d encounters", len(encounters))
        return encounters

    async def pull_documents(
        self,
        patient_id: Optional[str] = None,
        doc_type: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Pull DocumentReference resources (clinical notes, OASIS, orders).

        Args:
            patient_id: Scope to specific patient
            doc_type: LOINC code for document type (e.g., '34133-9' for summarization)

        Returns:
            List of DocumentReference resource dicts with decoded content
        """
        params: Dict[str, Any] = {"_count": 20, "status": "current"}
        if patient_id:
            params["patient"] = patient_id
        if doc_type:
            params["type"] = doc_type

        documents = await self._fetch_all_pages("DocumentReference", params)
        logger.info("Fetched %d document references", len(documents))
        return documents

    async def pull_conditions(
        self,
        patient_id: Optional[str] = None,
        clinical_status: str = "active",
    ) -> List[Dict[str, Any]]:
        """
        Pull Condition resources (diagnoses and problems).

        Args:
            patient_id: Scope to specific patient
            clinical_status: FHIR clinical-status code (active, resolved, etc.)

        Returns:
            List of Condition resource dicts
        """
        params: Dict[str, Any] = {
            "_count": 100,
            "clinical-status": clinical_status,
        }
        if patient_id:
            params["patient"] = patient_id

        conditions = await self._fetch_all_pages("Condition", params)
        logger.info("Fetched %d conditions", len(conditions))
        return conditions

    async def pull_procedures(
        self,
        patient_id: Optional[str] = None,
        date_from: Optional[datetime] = None,
    ) -> List[Dict[str, Any]]:
        """
        Pull Procedure resources.

        Args:
            patient_id: Scope to specific patient
            date_from: Only procedures performed after this date

        Returns:
            List of Procedure resource dicts
        """
        params: Dict[str, Any] = {"_count": 100}
        if patient_id:
            params["patient"] = patient_id
        if date_from:
            params["date"] = f"ge{date_from.strftime('%Y-%m-%d')}"

        procedures = await self._fetch_all_pages("Procedure", params)
        logger.info("Fetched %d procedures", len(procedures))
        return procedures

    def extract_patient_data(self, fhir_patient: Dict[str, Any]) -> Dict[str, Any]:
        """
        Extract standardized patient fields from a FHIR Patient resource.

        Args:
            fhir_patient: Raw FHIR Patient resource dict

        Returns:
            Normalized patient data dict for database insertion
        """
        # Extract name
        names = fhir_patient.get("name", [])
        primary_name = next((n for n in names if n.get("use") == "official"), names[0] if names else {})
        given = primary_name.get("given", [])
        first_name = given[0] if given else ""
        middle_name = given[1] if len(given) > 1 else None
        family = primary_name.get("family", "")

        # Extract identifiers
        identifiers = fhir_patient.get("identifier", [])
        mrn = None
        mbi = None
        for ident in identifiers:
            system = ident.get("system", "")
            value = ident.get("value", "")
            if "mrn" in system.lower() or ident.get("type", {}).get("text", "").lower() == "mrn":
                mrn = value
            elif "medicare" in system.lower() or "mbi" in system.lower():
                mbi = value

        # Extract telecom
        telecom = fhir_patient.get("telecom", [])
        phone = next((t["value"] for t in telecom if t.get("system") == "phone"), None)
        email = next((t["value"] for t in telecom if t.get("system") == "email"), None)

        # Extract address
        addresses = fhir_patient.get("address", [])
        address_data = None
        if addresses:
            addr = addresses[0]
            address_data = {
                "line": addr.get("line", []),
                "city": addr.get("city"),
                "state": addr.get("state"),
                "postalCode": addr.get("postalCode"),
                "country": addr.get("country", "US"),
            }

        # Extract insurance (Coverage resources need separate call)
        return {
            "fhir_patient_id": fhir_patient.get("id"),
            "first_name": first_name,
            "last_name": family,
            "middle_name": middle_name,
            "mrn": mrn,
            "mbi": mbi,
            "dob": fhir_patient.get("birthDate"),
            "gender": fhir_patient.get("gender"),
            "phone": phone,
            "email": email,
            "address": address_data,
        }

    async def fetch_document_content(self, document_reference: Dict[str, Any]) -> Optional[str]:
        """
        Extract text content from a FHIR DocumentReference resource.

        DocumentReference.content[].attachment can contain:
        - Inline base64-encoded text (attachment.data) — most common in EHR exports
        - External URL to fetch (attachment.url) — used by Cerner, Epic, etc.

        Args:
            document_reference: FHIR DocumentReference resource dict

        Returns:
            Decoded text content for NLP processing, or None if not retrievable
        """
        import base64

        content_list = document_reference.get("content", [])
        if not content_list:
            logger.debug(
                "DocumentReference %s has no content entries", document_reference.get("id")
            )
            return None

        for content_item in content_list:
            attachment = content_item.get("attachment", {})

            # Inline base64-encoded content (most common for clinical notes)
            if "data" in attachment:
                try:
                    raw = base64.b64decode(attachment["data"])
                    try:
                        return raw.decode("utf-8")
                    except UnicodeDecodeError:
                        return raw.decode("latin-1")
                except Exception as e:
                    logger.warning(
                        "Failed to decode base64 content on DocumentReference %s: %s",
                        document_reference.get("id"), e,
                    )
                    continue

            # External URL reference (Cerner, Epic, WellSky FHIR servers)
            if "url" in attachment:
                url = attachment["url"]
                content_type = attachment.get("contentType", "*/*")
                try:
                    token = await self._get_access_token()
                    resolved_url = (
                        url if url.startswith("http")
                        else f"{self.fhir_base_url}/{url.lstrip('/')}"
                    )
                    async with httpx.AsyncClient(timeout=30.0) as http_client:
                        response = await http_client.get(
                            resolved_url,
                            headers={
                                "Authorization": f"Bearer {token}",
                                "Accept": content_type,
                            },
                        )
                        response.raise_for_status()
                        return response.text
                except Exception as e:
                    logger.warning(
                        "Failed to fetch document content from URL %s: %s", url, e,
                    )
                    continue

        logger.warning(
            "Could not extract content from DocumentReference %s — no data or url attachment found",
            document_reference.get("id"),
        )
        return None

    async def connect(self, fhir_url: str, client_id: str, client_secret: str, token_url: str) -> None:
        """
        Re-initialize connection for a specific agency's FHIR endpoint.
        Useful when the client is shared across agencies.
        """
        self.fhir_base_url = fhir_url.rstrip("/")
        self.client_id = client_id
        self.client_secret = client_secret
        self.token_url = token_url
        self._access_token = None
        self._token_expires_at = None
        logger.info("FHIR client connected to %s", fhir_url)
