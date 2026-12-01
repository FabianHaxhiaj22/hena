"""Hëna data pipeline: health-sector procurement data into the Hëna database.

Every value is loaded as origin "real" with its source URL and a link to the
cached raw response (raw_documents). See pipeline/README.md.
"""

import os

__version__ = "0.2.0"

# Generic contact placeholder: never a personal email (see docs/development.md → Privacy setup).
CONTACT = os.environ.get("HENA_CRAWLER_CONTACT", "contact via the Hena project maintainers")
USER_AGENT = f"HenaResearchBot/{__version__} (university research project; {CONTACT})"
MAX_REQUESTS_PER_SECOND = 1.0
