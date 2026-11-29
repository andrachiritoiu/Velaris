"""JSON and PDF projections of the same validated security report."""

from __future__ import annotations

import json

from .models import SecurityReport


class PdfExportError(RuntimeError):
    """The optional PDF renderer is unavailable or failed."""


def export_json(report: SecurityReport) -> bytes:
    """Pretty JSON generated from the same model used by the API/frontend."""
    return (
        json.dumps(
            report.model_dump(mode="json"),
            indent=2,
            sort_keys=True,
            ensure_ascii=True,
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")


def _text(value: object) -> str:
    # Helvetica's core font is Latin-1; replace unsupported glyphs rather than
    # letting fpdf raise while exporting real evidence.
    return str(value).encode("latin-1", "replace").decode("latin-1")


def export_pdf(report: SecurityReport) -> bytes:
    """Render a professional PDF containing the report's actual values."""
    try:
        from fpdf import FPDF
    except Exception as exc:  # noqa: BLE001
        raise PdfExportError("PDF renderer is unavailable") from exc

    try:
        pdf = FPDF(format="A4")
        pdf.set_auto_page_break(auto=True, margin=15)
        pdf.set_margins(15, 15, 15)
        pdf.add_page()

        def heading(text: str, size: int = 12) -> None:
            pdf.set_font("Helvetica", "B", size)
            pdf.set_text_color(24, 36, 52)
            pdf.cell(0, 8, _text(text), new_x="LMARGIN", new_y="NEXT")
            pdf.set_text_color(20, 20, 20)

        def body(text: str, size: int = 9) -> None:
            pdf.set_font("Helvetica", "", size)
            pdf.multi_cell(0, 5, _text(text), new_x="LMARGIN", new_y="NEXT")
            pdf.ln(1)

        def row(label: str, value: object) -> None:
            pdf.set_font("Helvetica", "B", 9)
            pdf.multi_cell(0, 5, _text(f"{label}: {value}"), new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 9)

        pdf.set_fill_color(20, 34, 52)
        pdf.rect(0, 0, 210, 28, style="F")
        pdf.set_text_color(255, 255, 255)
        pdf.set_font("Helvetica", "B", 17)
        pdf.set_xy(15, 10)
        pdf.cell(0, 8, "OrbitalShield C3-ORBIT", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 9)
        pdf.set_x(15)
        pdf.cell(0, 5, "Security Validation Report - simulation evidence", new_x="LMARGIN", new_y="NEXT")
        pdf.set_text_color(20, 20, 20)
        pdf.set_y(36)

        heading("Report identification", 13)
        row("Report ID", report.metadata.report_id)
        row("Simulation ID", report.metadata.simulation_id)
        row("Generated (UTC)", report.metadata.generated_at.isoformat())
        row("Application version", report.metadata.application_version)
        row("Git commit", report.metadata.git_commit or "not available")
        row("Simulation mode", report.metadata.simulation_mode)
        row("Scenario", report.metadata.scenario_identifier or "not specified")
        row("Schema version", report.schema_version)
        row("Overall status", report.overall_status.value)

        heading("Executive security summary", 13)
        body(
            "This report records the outcome of real local cryptographic operations and "
            "security validation checks. It is simulation evidence, not a production "
            "assurance certification. QKD is emulated and is not physical quantum key "
            "distribution."
        )

        heading("Cryptographic configuration", 13)
        for label, item in (
            ("Key establishment", report.cryptographic_configuration.key_establishment),
            ("Authentication", report.cryptographic_configuration.authentication),
            ("Payload encryption", report.cryptographic_configuration.payload_encryption),
            ("Key derivation", report.cryptographic_configuration.key_derivation),
        ):
            row(label, f"{item.algorithm} | provider: {item.provider} | used: {item.used}")
        row("QKD", "emulated" if report.cryptographic_configuration.qkd_emulated else "not emulated")

        heading("Security validation results", 13)
        for check in report.validation_checks:
            pdf.set_font("Helvetica", "B", 9)
            pdf.cell(0, 5, _text(f"{check.status.value} | {check.title}"), new_x="LMARGIN", new_y="NEXT")
            body(f"Expected: {check.expected}", 8)
            body(f"Observed: {check.observed}", 8)
            body(f"Evidence source: {check.evidence_source}", 8)
            body(f"Duration: {check.duration_ms if check.duration_ms is not None else '-'} ms", 8)
            if check.error:
                body(f"Error: {check.error}", 8)

        heading("Performance measurements", 13)
        for label, value in (
            ("Handshake", report.performance.handshake_ms),
            ("Key generation", report.performance.key_generation_ms),
            ("Key encapsulation", report.performance.key_encapsulation_ms),
            ("Key decapsulation", report.performance.key_decapsulation_ms),
            ("Signature generation", report.performance.signature_generation_ms),
            ("Signature verification", report.performance.signature_verification_ms),
            ("Key derivation", report.performance.key_derivation_ms),
            ("Payload encryption", report.performance.payload_encryption_ms),
            ("Payload decryption", report.performance.payload_decryption_ms),
            ("QKD-to-PQC recovery", report.performance.qkd_to_pqc_recovery_ms),
            ("Total validation", report.performance.total_validation_ms),
        ):
            row(label, f"{value} ms" if value is not None else "-")

        heading("Limitations", 13)
        for item in report.limitations:
            body(f"- {item}", 8)

        heading("EU space data provenance", 13)
        body(
            "Each external space-data source is classified by how it was used. "
            "Only sources marked as used in the assessment can influence a finding.",
            8,
        )
        provenance = report.simulation_context.get("data_provenance", [])
        if isinstance(provenance, list) and provenance:
            for item in provenance:
                if not isinstance(item, dict):
                    continue
                source = item.get("source", "source")
                classification = item.get("classification", "-")
                used = "yes" if item.get("used_in_assessment") else "no"
                row(str(source), f"{classification} | used in assessment: {used}")
                body(f"Simulated: {'yes' if item.get('simulated') else 'no'}", 8)
                body(f"Dataset: {item.get('dataset', '-')}", 8)
                if item.get("source_url"):
                    body(f"Source: {item['source_url']}", 8)
                if item.get("sha256"):
                    body(f"SHA-256: {item['sha256']}", 8)
                if item.get("parameters"):
                    body(f"Parameters: {item['parameters']}", 8)
                if item.get("processing"):
                    body(f"Processing: {item['processing']}", 8)
                if item.get("derivation"):
                    body(f"Derivation: {item['derivation']}", 8)
                if item.get("modules"):
                    body(f"Modules: {', '.join(str(module) for module in item['modules'])}", 8)
                if item.get("impact"):
                    body(f"Impact: {item['impact']}", 8)
                if item.get("reason"):
                    body(f"Reason: {item['reason']}", 8)
        else:
            body("No external space-data provenance was recorded for this report.", 8)

        if report.benchmark_evidence:
            heading("Cryptographic performance benchmark", 13)
            evidence = report.benchmark_evidence

            def measured(value: object, unit: str) -> str:
                return "—" if value is None else f"{value} {unit}"

            row("Benchmark ID", evidence.get("benchmark_id", "-"))
            row("Generated (UTC)", evidence.get("generated_at", "-"))
            row(
                "Classical handshake median",
                measured(evidence.get("classical_handshake_median_ms"), "ms"),
            )
            row(
                "PQC handshake median",
                measured(evidence.get("pqc_handshake_median_ms"), "ms"),
            )
            row(
                "Classical serialized handshake",
                measured(evidence.get("classical_handshake_bytes"), "bytes"),
            )
            row(
                "PQC serialized handshake",
                measured(evidence.get("pqc_handshake_bytes"), "bytes"),
            )
            row("Migration assessment", evidence.get("migration_outcome", "-"))
            body(str(evidence.get("note", "")), 8)

        heading("Report integrity", 13)
        body(
            "SHA-256 digest over the canonical JSON report, excluding the digest field. "
            "This detects accidental modification; it is not a digital signature and does "
            "not prove authenticity.",
            8,
        )
        pdf.set_font("Courier", "", 7)
        pdf.multi_cell(0, 4, _text(report.digest or "not available"), new_x="LMARGIN", new_y="NEXT")
        pdf.ln(2)
        pdf.set_font("Helvetica", "", 8)
        pdf.multi_cell(
            0,
            4,
            _text(
                "Generated by OrbitalShield. No private keys, raw QKD keys, shared secrets, "
                "session encryption keys, credentials, or plaintext payloads are included."
            ),
            new_x="LMARGIN",
            new_y="NEXT",
        )
        output = pdf.output()
        return bytes(output)
    except PdfExportError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise PdfExportError("PDF export failed") from exc


__all__ = ["PdfExportError", "export_json", "export_pdf"]
