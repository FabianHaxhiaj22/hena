"""The tender dossier: one tender's risk story as a PDF, generated on the server.

content.py collects what the dossier says, only from the model outputs and tender facts
already stored (the same sources as the tender page). pdf.py lays it out with ReportLab in
the app's editorial style, with the app's own fonts embedded so ë and ç always print.

The dossier reads and never writes. It never calls the LLM: "Ma shpjego" uses a cached,
grounded LLM text when one exists for the current facts, otherwise the template. Analyst
labels and notes are internal and are never read (content.TABLES is the whole list of
tables the dossier may touch, and a test enforces it).
"""
