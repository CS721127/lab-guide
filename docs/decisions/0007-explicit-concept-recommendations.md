# ADR-0007: Recommend exercises through manual concept relationships

Date: 2026-11-03. Status: adopted.

## Problem and decision

Previously, verification was followed by a list of all other published exercises with
little justification. Now an `exercise_concepts` relation table links exercise
versions to six allowed concepts, using the existing PostgreSQL rather than a new
graph database or a model asked to judge mastery.

A new teacher package may provide `concepts` in `public_snapshot`, frozen with the
course version; an untagged old package serialises without an added empty field, so
old snapshot hashes are not rewritten. Self-authored legacy courses are supplemented
through an explicit `concept_links.json`, without changing text, code or tests.
Existing relations cannot be overwritten; the application has read and insert
permissions only, and changing a tag requires a new version.

Only after the current saved code passes independent verification does the system
recommend other published exercises that share a concept. Ordering favours exercises
not previously verified, then more shared concepts, then a stable exercise ID. The
shared concept is shown; an exercise verified before is marked "practice again". No
inference is made about whether the learner has or has not mastered a concept.

## Evidence and limits

Regression checks cover old-snapshot compatibility, frozen tags, no recommendation
when there is no shared concept, and re-verification after an edit. The real UI shows
the EOF, file-reading and error-handling relationships between the line-count and
byte-count exercises. This rule is an explainable course relationship, not an
adaptive mastery model; transfer performance and real learning effect need separate
measurement.

Package serialisation follows the
[Pydantic serialization documentation](https://docs.pydantic.dev/latest/concepts/serialization/#model-serializers);
existing course-content SHA-256 values remain unchanged.
