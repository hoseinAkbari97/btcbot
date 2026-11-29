from app.services.validation.authorization import (
    AuthorizationDecision,
    AuthorizationGate,
    AuthorizationRecord,
)


class FixedProvider:
    def __init__(self, record: AuthorizationRecord) -> None:
        self.record = record

    def find(self, reference: str) -> AuthorizationRecord | None:
        return self.record if reference == self.record.reference else None


def test_default_gate_denies_missing_and_fabricated_references() -> None:
    gate = AuthorizationGate()
    missing = gate.authorize("oos")
    assert missing.allowed is False
    assert missing.state == "unavailable"

    fabricated = gate.authorize("oos", "invented-oos-token")
    assert fabricated.allowed is False
    assert fabricated.state == "not_authorized"
    assert "no recorded authorization" in fabricated.reason


def test_oos_is_denied_without_an_explicit_active_record() -> None:
    gate = AuthorizationGate()
    decision = gate.authorize("oos", "O-2A")
    assert decision.allowed is False
    assert decision.state == "not_authorized"


def test_revoked_and_incomplete_records_never_authorize() -> None:
    revoked = FixedProvider(
        AuthorizationRecord(
            reference="revoked-1",
            stage="stage3i",
            gate="gate5",
            status="revoked",
            roles=("oos",),
        )
    )
    assert AuthorizationGate([revoked]).authorize("oos", "revoked-1").state == "revoked"

    incomplete = FixedProvider(
        AuthorizationRecord(
            reference="blank-1", stage="", gate="gate5", status="active", roles=("oos",)
        )
    )
    decision = AuthorizationGate([incomplete]).authorize("oos", "blank-1")
    assert decision.allowed is False
    assert decision.state == "invalid"


def test_explicit_supplied_record_checks_role_without_creating_authorization() -> None:
    provider = FixedProvider(
        AuthorizationRecord(
            reference="external-1",
            stage="stage3i",
            gate="gate5",
            status="active",
            roles=("development",),
        )
    )
    gate = AuthorizationGate([provider])
    allowed = gate.authorize("development", "external-1")
    denied = gate.authorize("oos", "external-1")

    assert allowed == AuthorizationDecision(
        allowed=True,
        state="authorized",
        reference="external-1",
        reason="explicit active authorization names this stage, gate and role",
    )
    assert denied.allowed is False
    assert denied.state == "not_authorized"
