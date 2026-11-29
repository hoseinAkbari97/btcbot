"""Descriptive multiple-testing and selection-bias disclosure."""

from __future__ import annotations

from dataclasses import dataclass

from app.schemas.hypothesis import MultipleTestingDiagnostics, SelectionDisclosure


@dataclass(frozen=True)
class BiasInput:
    linked_experiments: int
    distinct_configurations: int
    recorded_variants: int
    family_hypotheses: int
    selection: SelectionDisclosure
    validation_link_count: int = 0
    oos_link_count: int = 0
    oos_authorization_states: tuple[str, ...] = ()


def assess_selection_bias(data: BiasInput) -> MultipleTestingDiagnostics:
    """Report counts and warnings without correcting or hiding them."""
    warnings: list[str] = []
    if data.linked_experiments != data.distinct_configurations:
        warnings.append(
            "some experiments share a configuration; repetitions do not add "
            "independent evidence"
        )
    if data.linked_experiments >= 5:
        warnings.append(
            f"{data.linked_experiments} experiments are linked to this hypothesis; "
            "false confidence from repeated testing is possible"
        )
    if data.distinct_configurations >= 5:
        warnings.append(
            f"{data.distinct_configurations} configurations were tested; selection "
            "bias is possible"
        )
    if data.recorded_variants > 1:
        warnings.append(
            f"{data.recorded_variants} variants were recorded; rejected variants "
            "remain visible"
        )
    if data.selection.selected_after_inspection:
        warnings.append(
            "this result was selected after inspecting alternatives; it is not "
            "pre-registered confirmation"
        )
    if data.selection.validation_used_for_selection or data.validation_link_count > 1:
        warnings.append(
            "validation was used or linked more than once; one-look discipline "
            "must be independently verified"
        )
    if data.selection.oos_partition_exposed or data.oos_link_count:
        warnings.append(
            "an OOS partition is recorded as exposed or linked; no performance "
            "claim follows from exposure alone"
        )
    if any(
        state
        in {
            "oos_authorized",
            "oos_execution_completed",
            "oos_result_verified",
            "authorized",
        }
        for state in data.oos_authorization_states
    ):
        warnings.append(
            "a plan records an OOS authorization/execution state; verify the "
            "governance record before treating it as confirmatory"
        )
    return MultipleTestingDiagnostics(
        linked_experiments=data.linked_experiments,
        distinct_configurations=data.distinct_configurations,
        recorded_variants=max(data.recorded_variants, data.selection.variants_tested),
        family_hypotheses=data.family_hypotheses,
        selected_after_inspection=data.selection.selected_after_inspection,
        validation_used_for_selection=data.selection.validation_used_for_selection,
        oos_partition_exposed=(
            data.selection.oos_partition_exposed or data.oos_link_count > 0
        ),
        warnings=tuple(warnings),
    )
