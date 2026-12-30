-- 在已完成 migrate 的目标库中执行一次。恢复演练请先确认所选库为隔离库。
CREATE SQL SECURITY INVOKER VIEW v_stage_tasks AS
SELECT s.user_id, s.id AS stage_id, s.name AS stage_name,
       COUNT(t.id) AS task_count,
       SUM(CASE WHEN t.status=1 THEN 1 ELSE 0 END) AS done_count
FROM stage s LEFT JOIN task t ON t.stage_id=s.id AND t.user_id=s.user_id
GROUP BY s.user_id, s.id, s.name;

CREATE SQL SECURITY INVOKER VIEW v_paper_results AS
SELECT p.user_id, p.stage_id, p.id AS paper_id, p.title, p.score, p.total_score,
       p.submitted_at, COUNT(a.id) AS answer_count
FROM paper p LEFT JOIN answer_record a ON a.paper_id=p.id AND a.user_id=p.user_id
WHERE p.status='submitted'
GROUP BY p.id, p.user_id, p.stage_id, p.title, p.score, p.total_score, p.submitted_at;

CREATE SQL SECURITY INVOKER VIEW v_admin_ai_daily AS
SELECT DATE(issued.created_at + INTERVAL 8 HOUR) AS local_day,
       issued.biz_type, issued.status, COUNT(*) AS calls,
       SUM(issued.prompt_tokens + issued.completion_tokens) AS total_tokens
FROM ai_call_log issued
GROUP BY DATE(issued.created_at + INTERVAL 8 HOUR), issued.biz_type, issued.status;
