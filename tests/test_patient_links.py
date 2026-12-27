from playwright.sync_api import Page, expect
from orthanc_api_client import OrthancApiClient
from helpers import *
from urllib.parse import urljoin
import requests

CONFIG_NAME = "conf-patient-links"
COMPOSE_FILE = "docker-compose.no-auth.yml"
HAS_KEYCLOAK = False
HAS_NGINX = False

ORTHANC_CONFIG = {
    "AuthenticationEnabled": False
}


def test_same_patient_link_with_special_characters(page: Page, orthanc_api: OrthancApiClient, orthanc_url):
    orthanc_api.delete_all_content()

    # 2 studies for "TEST&1" and 1 study for another patient whose PatientID also starts with "TEST"
    studies_ids = []
    for patient_id, study_description in [
        ("TEST&1", "first"),
        ("TEST&1", "second"),
        ("TEST_2", "other patient")
    ]:
        response = requests.post(urljoin(orthanc_url, "/tools/create-dicom"), json={
            "Tags": {
                "PatientID": patient_id,
                "StudyDescription": study_description
            }
        })
        response.raise_for_status()
        studies_ids.append(response.json()["ParentStudy"])

    page.goto("/ui/app/")
    open_study(page, studies_ids[0])
    page.get_by_role("link", name="Show them!").click()

    expect(page.locator("#filter-PatientID")).to_have_value('"TEST&1"')
    expect(get_collapsed_studies(page)).to_have_count(2, timeout=2000)
    expect(get_collapsed_studies(page).filter(has_text="other patient")).to_have_count(0)
