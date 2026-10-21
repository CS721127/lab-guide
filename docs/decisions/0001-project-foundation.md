# ADR-0001: Monorepo and canonical project directory

## Status

Accepted for the initial implementation.

## Date

2026-10-21

## Context

LabGuide combines a web application, API, execution worker, course content and
evaluation research. The user selected `/path/to/LabGuide` as the
main project folder and requires a documented, step-by-step development history.

## Decision

Maintain these components in one repository using the directory layout in the
v1.0 plan. Preserve that plan unchanged under `docs/reference`. Store current
tasks in `tasks/todo.md`, design decisions in `docs/decisions`, and dated teaching
and verification records in `docs/development`.

## Alternatives

Separate repositories provide independent releases but add synchronization work
before any component has an independent consumer. The other empty LabGuide
folder would conflict with the user's explicit directory choice.

## Consequences

One commit can connect a schema, sample and verification record. Student content
and private grading still require explicit service-side permission boundaries;
separate folders alone do not enforce access control. Planned capabilities must
remain labelled as planned until verified.
