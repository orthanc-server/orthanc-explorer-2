from playwright.sync_api import sync_playwright, Page, expect
from orthanc_api_client import OrthancApiClient
from helpers import *
import pytest
import pathlib
import re
import requests
from urllib.parse import urljoin

here = pathlib.Path(__file__).parent.resolve()

CONFIG_NAME = "conf2"
COMPOSE_FILE = "docker-compose.no-auth.yml"
HAS_KEYCLOAK = False
HAS_NGINX = False


ORTHANC_CONFIG = {
    "AuthenticationEnabled": False,

    # Orthanc is its own remote modality
    "DicomAet": "ORTHANC",
    "DicomPort": 4242,
    "DicomModalities": {
        "self": ["ORTHANC", "127.0.0.1", 4242]
    },
    
    "OrthancExplorer2": {
        "UiOptions": {
            "StudyListSearchMode": "search-button"
        }
    }
}


def test_search_study_list(page: Page, orthanc_api: OrthancApiClient):
    orthanc_api.delete_all_content()

    orthanc_api.upload_file(here / "stimuli/TEST_1/10.dcm")
    orthanc_api.upload_file(here / "stimuli/TEST_1/12.dcm")

    expect(page.locator("#filter-PatientName")).to_be_visible()

    # search for a PatientName that exists
    page.locator("#filter-PatientName").fill("Te")
    page.locator('#search').click()
    expect(get_collapsed_studies(page)).to_have_count(1, timeout=2000)

    # search for a PatientName that does not exist
    page.locator("#filter-PatientName").fill("Arn")
    page.locator('#search').click()
    expect(get_collapsed_studies(page)).to_have_count(0, timeout=2000)


def test_sort_remote_studies(page: Page, orthanc_api: OrthancApiClient, orthanc_url):
    orthanc_api.delete_all_content()

    # the studies are not created in the order of any of the tested columns
    for patient_id, patient_name, study_date in [
        ("SORT_2", "Bbb", "20240101"),
        ("SORT_3", "Aaa", "20230101"),
        ("SORT_1", "Ccc", "20250101")
    ]:
        requests.post(urljoin(orthanc_url, "/tools/create-dicom"), json={
            "Tags": {
                "PatientID": patient_id,
                "PatientName": patient_name,
                "StudyDate": study_date
            }
        }).raise_for_status()

    def expect_order(names):
        expect(get_collapsed_studies(page)).to_have_text([re.compile(n) for n in names], timeout=2000)

    page.goto('/ui/app/filtered-studies?source-type=dicom&remote-source=self&PatientID=SORT_')
    expect(get_collapsed_studies(page)).to_have_count(3, timeout=5000)

    with TestContext("Sort by PatientName, ascending then descending"):
        page.locator(".study-column-titles").get_by_text("Patient Name").click()
        expect_order(["Aaa", "Bbb", "Ccc"])
        page.locator(".study-column-titles").get_by_text("Patient Name").click()
        expect_order(["Ccc", "Bbb", "Aaa"])

    with TestContext("Sort by another column"):
        page.locator(".study-column-titles").get_by_text("Patient ID").click()
        expect_order(["Ccc", "Bbb", "Aaa"])
        page.locator(".study-column-titles").get_by_text("Study Date").click()
        expect_order(["Aaa", "Bbb", "Ccc"])

    with TestContext("The order is kept when searching again"):
        page.locator(".study-column-titles").get_by_text("Study Date").click()
        expect_order(["Ccc", "Bbb", "Aaa"])
        page.locator('#search').click()
        expect_order(["Ccc", "Bbb", "Aaa"])
