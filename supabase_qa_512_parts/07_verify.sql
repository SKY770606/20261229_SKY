-- Step 07: run after all six insert files.
BEGIN;
-- Advance the identity sequence so the next new row can receive ID 301.
SELECT pg_catalog.setval(
    pg_catalog.pg_get_serial_sequence('public.qa_512', 'id'),
    (SELECT max(id) FROM public.qa_512),
    true
);

ANALYZE public.qa_512;
COMMIT;

-- On a new table, expect 300 rows, IDs 1..300, and 512 for both dimensions.
SELECT
    count(*) AS total_rows,
    count(*) FILTER (WHERE id BETWEEN 1 AND 300) AS imported_rows,
    min(id) AS min_id,
    max(id) AS max_id,
    min(extensions.vector_dims(embedding)) AS min_dimensions,
    max(extensions.vector_dims(embedding)) AS max_dimensions
FROM public.qa_512;

-- Expect zero rows: all source IDs 1..300 should be present.
SELECT expected.id AS missing_id
FROM generate_series(1, 300) AS expected(id)
LEFT JOIN public.qa_512 AS actual ON actual.id = expected.id
WHERE actual.id IS NULL;
