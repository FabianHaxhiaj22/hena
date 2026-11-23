import hena_pipeline


def test_polite_defaults():
    assert hena_pipeline.MAX_REQUESTS_PER_SECOND <= 1.0
    assert "@" not in hena_pipeline.USER_AGENT  # never a personal email
