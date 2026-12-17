# ADR-0001: Monorepo and canonical project directory

## Status

Accepted for the initial implementation.

## Date

2026-10-21

## Context

LabGuide combines a web application, API, execution worker, course content and
evaluation research. A single project folder is used, with a documented,
step-by-step development history.

## Decision

Maintain these components in one repository using the documented directory layout.
Design decisions are kept in `docs/decisions`; guides and evaluation material are
in `docs/guides`. Generated verification reports are written locally under
`docs/reports/` and are git-ignored.

## Alternatives

Separate repositories provide independent releases but add synchronization work
before any component has an independent consumer. Keeping a second empty folder
would create ambiguity about the canonical project location.

## Consequences

One commit can connect a schema, sample and verification record. Student content
and private grading still require explicit service-side permission boundaries;
separate folders alone do not enforce access control. Planned capabilities must
remain labelled as planned until verified.
