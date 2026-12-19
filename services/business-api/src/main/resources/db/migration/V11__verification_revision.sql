-- Catalog publication and source permissions invalidate the complete snapshot.
-- Human edits only invalidate recommendations that selected the edited variant.
ALTER TABLE catalog_state
    ADD COLUMN verification_revision BIGINT NOT NULL DEFAULT 0;

ALTER TABLE facet_verification
    ADD COLUMN verification_revision BIGINT NOT NULL DEFAULT 0;
