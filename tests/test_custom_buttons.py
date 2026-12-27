from playwright.sync_api import Page
from orthanc_api_client import OrthancApiClient
from helpers import *
import pathlib

here = pathlib.Path(__file__).parent.resolve()

CONFIG_NAME = "conf-custom-buttons"
COMPOSE_FILE = "docker-compose.no-auth.yml"
HAS_KEYCLOAK = False
HAS_NGINX = False

ORTHANC_CONFIG = {
    "AuthenticationEnabled": False,

    "OrthancExplorer2": {
        "UiOptions": {
            "CustomButtons": {
                "study": [
                    {
                        "HttpMethod": "POST",
                        "Id": "custom-button-array-payload",
                        "Tooltip": "Post an array",
                        "Icon": "bi bi-broadcast",
                        "Url": "../../tools/custom-button-test",
                        "Payload": {
                            "Resources": ["{UUID}", "{PatientID}"],
                            "Constants": ["a", "b"],
                            "Mixed": ["{PatientID}", 1, True],
                            "Objects": [{"id": "{UUID}"}]
                        }
                    }
                ]
            }
        }
    }
}


def test_array_in_payload(page: Page, orthanc_api: OrthancApiClient):
    orthanc_api.delete_all_content()

    instances_ids = orthanc_api.upload_file(here / "stimuli/TEST_1/10.dcm")
    study_id = orthanc_api.instances.get_parent_study_id(instances_ids[0])

    # this route does not exist in Orthanc, we only check the payload sent by the UI
    page.route("**/tools/custom-button-test", lambda route: route.fulfill(json={}))

    open_study(page, study_id)

    with page.expect_request("**/tools/custom-button-test", timeout=5000) as request_info:
        page.locator('button[title="Post an array"]').click()

    assert request_info.value.post_data_json == {
        "Resources": [study_id, "TEST_1"],
        "Constants": ["a", "b"],
        "Mixed": ["TEST_1", 1, True],
        "Objects": [{"id": study_id}]
    }
