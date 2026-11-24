import pytest

from synthetic.generate import generate

# A fixed, NON-secret seed for tests only. The real dataset uses HENA_SYNTH_SEED from .env,
# so the planted anomaly positions in the app stay unknown to anyone reading the tests.
TEST_SEED = "hena-tests-not-the-real-seed"


@pytest.fixture(scope="session")
def generated():
    return generate(TEST_SEED, scale=0.1)


@pytest.fixture(scope="session")
def dataset(generated):
    return generated[0]


@pytest.fixture(scope="session")
def answer_key(generated):
    return generated[1]
