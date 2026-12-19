# Changelog

All notable changes per version, newest first.

## [Unreleased]

## [v1.1] - 2026-12-18
Results unchanged (2023: RBC €461, LP €5,304).

### Added
- Documentation: how the model works (docs/model.md), findings (docs/findings.md) and lessons learned (docs/lessons-learned.md).
- Figures: dispatch on two example days, cost and savings per component, winter peaks.
- Tests that pin the 2023 results.

### Fixed
- The GTV estimate in the README used the wrong peak.

## [v1.0] - 2026-11-22
First version: battery dispatch for a 4,500 m² office with a 241 kWh / 99 kW battery and 190 kWp PV, using 2023 day-ahead prices and Liander 2026 tariffs.
- Rule-based peak shaving (RBC) compared with a perfect-foresight LP (Pyomo/HiGHS).
- Results 2023: RBC saves €461, LP €5,304 (upper bound).
- Sensitivity analysis for the battery wear cost.
- Assumptions register.