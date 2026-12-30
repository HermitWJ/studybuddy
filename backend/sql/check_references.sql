-- 只读检查。先选择学程 MySQL 库，返回空结果表示未发现孤儿或复合键错配。
SELECT * FROM (
SELECT 'ai_call_log_stage_id_e2802349_fk_stage_id' AS fk_name, COUNT(*) AS missing FROM ai_call_log c LEFT JOIN stage p ON c.stage_id=p.id WHERE c.stage_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'ai_call_log_user_id_bbc67c5e_fk_users_id' AS fk_name, COUNT(*) AS missing FROM ai_call_log c LEFT JOIN users p ON c.user_id=p.id WHERE c.user_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'fk_ai_call_log_stage_pair' AS fk_name, COUNT(*) AS missing FROM ai_call_log c LEFT JOIN stage p ON c.stage_id=p.id AND c.user_id=p.user_id WHERE c.stage_id IS NOT NULL AND c.user_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'answer_record_paper_id_2cc24d81_fk_paper_id' AS fk_name, COUNT(*) AS missing FROM answer_record c LEFT JOIN paper p ON c.paper_id=p.id WHERE c.paper_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'answer_record_question_id_79b4b730_fk_question_id' AS fk_name, COUNT(*) AS missing FROM answer_record c LEFT JOIN question p ON c.question_id=p.id WHERE c.question_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'answer_record_user_id_a62ecccf_fk_users_id' AS fk_name, COUNT(*) AS missing FROM answer_record c LEFT JOIN users p ON c.user_id=p.id WHERE c.user_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'fk_answer_record_paper_pair' AS fk_name, COUNT(*) AS missing FROM answer_record c LEFT JOIN paper p ON c.paper_id=p.id AND c.user_id=p.user_id WHERE c.paper_id IS NOT NULL AND c.user_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'fk_answer_record_paper_question_pair' AS fk_name, COUNT(*) AS missing FROM answer_record c LEFT JOIN paper_question p ON c.paper_id=p.paper_id AND c.question_id=p.question_id WHERE c.paper_id IS NOT NULL AND c.question_id IS NOT NULL AND p.paper_id IS NULL
UNION ALL
SELECT 'check_in_stage_id_662b5f4d_fk_stage_id' AS fk_name, COUNT(*) AS missing FROM check_in c LEFT JOIN stage p ON c.stage_id=p.id WHERE c.stage_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'check_in_user_id_5622394a_fk_users_id' AS fk_name, COUNT(*) AS missing FROM check_in c LEFT JOIN users p ON c.user_id=p.id WHERE c.user_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'fk_check_in_stage_pair' AS fk_name, COUNT(*) AS missing FROM check_in c LEFT JOIN stage p ON c.stage_id=p.id AND c.user_id=p.user_id WHERE c.stage_id IS NOT NULL AND c.user_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'course_stage_id_dd8a6c92_fk_stage_id' AS fk_name, COUNT(*) AS missing FROM course c LEFT JOIN stage p ON c.stage_id=p.id WHERE c.stage_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'fk_focus_session_stage_pair' AS fk_name, COUNT(*) AS missing FROM focus_session c LEFT JOIN stage p ON c.stage_id=p.id AND c.user_id=p.user_id WHERE c.stage_id IS NOT NULL AND c.user_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'fk_focus_session_task_pair' AS fk_name, COUNT(*) AS missing FROM focus_session c LEFT JOIN task p ON c.task_id=p.id AND c.user_id=p.user_id AND c.stage_id=p.stage_id WHERE c.task_id IS NOT NULL AND c.user_id IS NOT NULL AND c.stage_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'focus_session_stage_id_a0318c2b_fk_stage_id' AS fk_name, COUNT(*) AS missing FROM focus_session c LEFT JOIN stage p ON c.stage_id=p.id WHERE c.stage_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'focus_session_task_id_44fdeb4e_fk_task_id' AS fk_name, COUNT(*) AS missing FROM focus_session c LEFT JOIN task p ON c.task_id=p.id WHERE c.task_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'focus_session_user_id_d0ecf790_fk_users_id' AS fk_name, COUNT(*) AS missing FROM focus_session c LEFT JOIN users p ON c.user_id=p.id WHERE c.user_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'goal_stage_id_dbfff9bc_fk_stage_id' AS fk_name, COUNT(*) AS missing FROM goal c LEFT JOIN stage p ON c.stage_id=p.id WHERE c.stage_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'fk_paper_stage_pair' AS fk_name, COUNT(*) AS missing FROM paper c LEFT JOIN stage p ON c.stage_id=p.id AND c.user_id=p.user_id WHERE c.stage_id IS NOT NULL AND c.user_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'paper_stage_id_b3e4fc51_fk_stage_id' AS fk_name, COUNT(*) AS missing FROM paper c LEFT JOIN stage p ON c.stage_id=p.id WHERE c.stage_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'paper_user_id_b79e8997_fk_users_id' AS fk_name, COUNT(*) AS missing FROM paper c LEFT JOIN users p ON c.user_id=p.id WHERE c.user_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'paper_question_paper_id_e201c3f8_fk_paper_id' AS fk_name, COUNT(*) AS missing FROM paper_question c LEFT JOIN paper p ON c.paper_id=p.id WHERE c.paper_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'paper_question_question_id_492f405a_fk_question_id' AS fk_name, COUNT(*) AS missing FROM paper_question c LEFT JOIN question p ON c.question_id=p.id WHERE c.question_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'question_course_id_d8bcc122_fk_course_id' AS fk_name, COUNT(*) AS missing FROM question c LEFT JOIN course p ON c.course_id=p.id WHERE c.course_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'question_created_by_7137e55f_fk_users_id' AS fk_name, COUNT(*) AS missing FROM question c LEFT JOIN users p ON c.created_by=p.id WHERE c.created_by IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'question_owner_id_af507692_fk_users_id' AS fk_name, COUNT(*) AS missing FROM question c LEFT JOIN users p ON c.owner_id=p.id WHERE c.owner_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'resource_course_id_bdea4a80_fk_course_id' AS fk_name, COUNT(*) AS missing FROM resource c LEFT JOIN course p ON c.course_id=p.id WHERE c.course_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'resource_created_by_30865d7f_fk_users_id' AS fk_name, COUNT(*) AS missing FROM resource c LEFT JOIN users p ON c.created_by=p.id WHERE c.created_by IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'resource_owner_id_835c3c7f_fk_users_id' AS fk_name, COUNT(*) AS missing FROM resource c LEFT JOIN users p ON c.owner_id=p.id WHERE c.owner_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'resource_note_resource_id_740f557b_fk_resource_id' AS fk_name, COUNT(*) AS missing FROM resource_note c LEFT JOIN resource p ON c.resource_id=p.id WHERE c.resource_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'resource_note_user_id_62e87c90_fk_users_id' AS fk_name, COUNT(*) AS missing FROM resource_note c LEFT JOIN users p ON c.user_id=p.id WHERE c.user_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'fk_review_log_user_word_pair' AS fk_name, COUNT(*) AS missing FROM review_log c LEFT JOIN user_word p ON c.user_word_id=p.id AND c.user_id=p.user_id WHERE c.user_word_id IS NOT NULL AND c.user_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'review_log_user_id_51e7a7f1_fk_users_id' AS fk_name, COUNT(*) AS missing FROM review_log c LEFT JOIN users p ON c.user_id=p.id WHERE c.user_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'review_log_user_word_id_2ce11109_fk_user_word_id' AS fk_name, COUNT(*) AS missing FROM review_log c LEFT JOIN user_word p ON c.user_word_id=p.id WHERE c.user_word_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'schedule_item_course_id_7cac8e81_fk_course_id' AS fk_name, COUNT(*) AS missing FROM schedule_item c LEFT JOIN course p ON c.course_id=p.id WHERE c.course_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'stage_user_id_50d2de9a_fk_users_id' AS fk_name, COUNT(*) AS missing FROM stage c LEFT JOIN users p ON c.user_id=p.id WHERE c.user_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'subtask_task_id_397fa5c0_fk_task_id' AS fk_name, COUNT(*) AS missing FROM subtask c LEFT JOIN task p ON c.task_id=p.id WHERE c.task_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'sys_log_user_id_4b944456_fk_users_id' AS fk_name, COUNT(*) AS missing FROM sys_log c LEFT JOIN users p ON c.user_id=p.id WHERE c.user_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'fk_task_course_pair' AS fk_name, COUNT(*) AS missing FROM task c LEFT JOIN course p ON c.course_id=p.id AND c.stage_id=p.stage_id WHERE c.course_id IS NOT NULL AND c.stage_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'fk_task_stage_pair' AS fk_name, COUNT(*) AS missing FROM task c LEFT JOIN stage p ON c.stage_id=p.id AND c.user_id=p.user_id WHERE c.stage_id IS NOT NULL AND c.user_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'task_course_id_5559635f_fk_course_id' AS fk_name, COUNT(*) AS missing FROM task c LEFT JOIN course p ON c.course_id=p.id WHERE c.course_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'task_stage_id_059ed990_fk_stage_id' AS fk_name, COUNT(*) AS missing FROM task c LEFT JOIN stage p ON c.stage_id=p.id WHERE c.stage_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'task_user_id_270d0bb2_fk_users_id' AS fk_name, COUNT(*) AS missing FROM task c LEFT JOIN users p ON c.user_id=p.id WHERE c.user_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'user_ai_config_user_id_5a4fea73_fk_users_id' AS fk_name, COUNT(*) AS missing FROM user_ai_config c LEFT JOIN users p ON c.user_id=p.id WHERE c.user_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'user_setting_user_id_b42228c4_fk_users_id' AS fk_name, COUNT(*) AS missing FROM user_setting c LEFT JOIN users p ON c.user_id=p.id WHERE c.user_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'user_word_user_id_6dfa5c32_fk_users_id' AS fk_name, COUNT(*) AS missing FROM user_word c LEFT JOIN users p ON c.user_id=p.id WHERE c.user_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'user_word_word_id_94e21ecf_fk_word_id' AS fk_name, COUNT(*) AS missing FROM user_word c LEFT JOIN word p ON c.word_id=p.id WHERE c.word_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'fk_video_record_course_pair' AS fk_name, COUNT(*) AS missing FROM video_record c LEFT JOIN course p ON c.course_id=p.id AND c.stage_id=p.stage_id WHERE c.course_id IS NOT NULL AND c.stage_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'fk_video_record_stage_pair' AS fk_name, COUNT(*) AS missing FROM video_record c LEFT JOIN stage p ON c.stage_id=p.id AND c.user_id=p.user_id WHERE c.stage_id IS NOT NULL AND c.user_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'video_record_course_id_4f6034e7_fk_course_id' AS fk_name, COUNT(*) AS missing FROM video_record c LEFT JOIN course p ON c.course_id=p.id WHERE c.course_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'video_record_stage_id_ad38442b_fk_stage_id' AS fk_name, COUNT(*) AS missing FROM video_record c LEFT JOIN stage p ON c.stage_id=p.id WHERE c.stage_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'video_record_user_id_06d977cd_fk_users_id' AS fk_name, COUNT(*) AS missing FROM video_record c LEFT JOIN users p ON c.user_id=p.id WHERE c.user_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'word_book_id_9c74c5e4_fk_word_book_id' AS fk_name, COUNT(*) AS missing FROM word c LEFT JOIN word_book p ON c.book_id=p.id WHERE c.book_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'word_book_created_by_f360b70e_fk_users_id' AS fk_name, COUNT(*) AS missing FROM word_book c LEFT JOIN users p ON c.created_by=p.id WHERE c.created_by IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'word_book_owner_id_0db9a5f9_fk_users_id' AS fk_name, COUNT(*) AS missing FROM word_book c LEFT JOIN users p ON c.owner_id=p.id WHERE c.owner_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'wrong_book_question_id_40be39ca_fk_question_id' AS fk_name, COUNT(*) AS missing FROM wrong_book c LEFT JOIN question p ON c.question_id=p.id WHERE c.question_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'wrong_book_user_id_54b1dec7_fk_users_id' AS fk_name, COUNT(*) AS missing FROM wrong_book c LEFT JOIN users p ON c.user_id=p.id WHERE c.user_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'wrong_collection_user_id_4ef19981_fk_users_id' AS fk_name, COUNT(*) AS missing FROM wrong_collection c LEFT JOIN users p ON c.user_id=p.id WHERE c.user_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'fk_wrong_collection_item_wrong_collection_pair' AS fk_name, COUNT(*) AS missing FROM wrong_collection_item c LEFT JOIN wrong_collection p ON c.collection_id=p.id AND c.user_id=p.user_id WHERE c.collection_id IS NOT NULL AND c.user_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'wrong_collection_ite_collection_id_85c26e3c_fk_wrong_col' AS fk_name, COUNT(*) AS missing FROM wrong_collection_item c LEFT JOIN wrong_collection p ON c.collection_id=p.id WHERE c.collection_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'wrong_collection_item_question_id_4967e294_fk_question_id' AS fk_name, COUNT(*) AS missing FROM wrong_collection_item c LEFT JOIN question p ON c.question_id=p.id WHERE c.question_id IS NOT NULL AND p.id IS NULL
UNION ALL
SELECT 'wrong_collection_item_user_id_a38eea9d_fk_users_id' AS fk_name, COUNT(*) AS missing FROM wrong_collection_item c LEFT JOIN users p ON c.user_id=p.id WHERE c.user_id IS NOT NULL AND p.id IS NULL
) violations WHERE missing>0;
