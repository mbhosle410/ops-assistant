from ops_assistant.config import Settings


def test_plain_host_urls_get_the_psycopg_driver():
    neon = "postgresql://ops:pw@ep-x.ap-southeast-1.aws.neon.tech/ops?sslmode=require&channel_binding=require"
    assert Settings(database_url=neon).database_url == (
        "postgresql+psycopg://ops:pw@ep-x.ap-southeast-1.aws.neon.tech/ops?sslmode=require&channel_binding=require"
    )
    assert Settings(database_url="postgres://a:b@h/db").database_url == "postgresql+psycopg://a:b@h/db"


def test_url_with_a_driver_is_left_alone():
    url = "postgresql+psycopg://ops:ops@localhost:5432/ops"
    assert Settings(database_url=url).database_url == url
