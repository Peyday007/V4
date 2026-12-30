-- Read-only, one already-recorded item-final event. No raw reason, measures,
-- prompts, provider bodies, credentials, source request or producer dispatch.
-- Safe to run ONLY via the existing authorized supervisor read path.
-- Exact original post-release lease/event taken from 52640466885.
WITH exact_event AS (
  SELECT e.id, e.at, e.outcome, e.reason
    FROM bin_events e
    JOIN work_items w ON w.id=e.work_item_id AND w.project_id=e.project_id
    JOIN work_leases l ON l.work_item_id=e.work_item_id AND l.project_id=e.project_id
        AND l.worker_id=e.worker_id AND l.lease_generation=1
   WHERE e.id='bev_20ade67262ec42dda1bd'
     AND e.work_item_id='wki_a76a72f8bdf84931ac3a'
     AND e.project_id='prj_10cb43246ad64cc1acaf'
     AND e.bin_id='bin_03210a8ec1524daf9480'
     AND w.orchestration_id='orc_7d82d4a24e8143cbb710'
     AND w.work_type='RESEARCH_FRAGMENT'
     AND e.event_type='FREE_LANE_ITEM'
     AND e.evidence_class='MEASURED'
     AND e.workload_class='RESEARCH_FRAGMENT'
     AND e.outcome='RELEASED_TRANSIENT'
     AND l.outcome='RELEASED'
     AND l.ended_at='2026-12-29T23:42:56.580Z'
     AND e.at='2026-12-29T23:42:56.901Z'
), tags(cause) AS (
  VALUES ('credentials'), ('task routing'), ('broken GPU'),
         ('provider availability'), ('database'), ('unclassified')
), prefixes AS (
  SELECT cause, 'model groq/openai/gpt-oss-120b: model call failed [' || cause || ']: ' AS prefix FROM tags
), matched AS (
  SELECT e.id, e.at, e.outcome, p.cause,
         CASE WHEN p.cause IS NOT NULL THEN substr(e.reason,length(p.prefix)+1) END AS private_words
    FROM exact_event e LEFT JOIN prefixes p ON substr(e.reason,1,length(p.prefix))=p.prefix
)
SELECT id, at, outcome, cause AS route_cause,
       CASE WHEN substr(private_words,1,16)='cheap lane HTTP '
         AND substr(private_words,17,1) IN ('4','5')
         AND substr(private_words,18,1) IN ('0','1','2','3','4','5','6','7','8','9')
         AND substr(private_words,19,1) IN ('0','1','2','3','4','5','6','7','8','9')
         AND substr(private_words,20) IN ('',' (standing source discovery)',' (standing claims extraction)')
       THEN substr(private_words,17,3) END AS cheap_lane_http_status
  FROM matched;
