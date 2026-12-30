-- 学程 MySQL 8.0.40 结构快照。由本地 SHOW CREATE TABLE 提取，已去掉自增游标。
-- 供审阅和画图使用。已有项目仅用 Django migrations 升级，勿向原库重复执行。
SET NAMES utf8mb4;

CREATE TABLE `auth_group` (
  `id` int NOT NULL AUTO_INCREMENT,
  `name` varchar(150) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `name` (`name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `core_task` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `title` varchar(100) NOT NULL,
  `done` tinyint(1) NOT NULL,
  `created_at` datetime(6) NOT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `django_content_type` (
  `id` int NOT NULL AUTO_INCREMENT,
  `app_label` varchar(100) NOT NULL,
  `model` varchar(100) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `django_content_type_app_label_model_76bd3d3b_uniq` (`app_label`,`model`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `django_migrations` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `app` varchar(255) NOT NULL,
  `name` varchar(255) NOT NULL,
  `applied` datetime(6) NOT NULL,
  PRIMARY KEY (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `django_session` (
  `session_key` varchar(40) NOT NULL,
  `session_data` longtext NOT NULL,
  `expire_date` datetime(6) NOT NULL,
  PRIMARY KEY (`session_key`),
  KEY `django_session_expire_date_a5c62663` (`expire_date`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `lab_sample` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `run` varchar(32) NOT NULL,
  `seq` int unsigned NOT NULL,
  `bucket` int unsigned NOT NULL,
  `answer` varchar(8) NOT NULL,
  `version` int unsigned NOT NULL,
  `created_at` datetime(6) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_sample_run_seq` (`run`,`seq`),
  KEY `idx_sample_range` (`run`,`bucket`,`seq`),
  CONSTRAINT `ck_sample_version` CHECK ((`version` >= 1)),
  CONSTRAINT `lab_sample_chk_1` CHECK ((`seq` >= 0)),
  CONSTRAINT `lab_sample_chk_2` CHECK ((`bucket` >= 0)),
  CONSTRAINT `lab_sample_chk_3` CHECK ((`version` >= 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `users` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `last_login` datetime(6) DEFAULT NULL,
  `username` varchar(64) NOT NULL,
  `password_hash` varchar(128) NOT NULL,
  `nickname` varchar(64) NOT NULL,
  `avatar` varchar(255) NOT NULL,
  `major` varchar(64) NOT NULL,
  `grade` varchar(32) NOT NULL,
  `role` varchar(16) NOT NULL,
  `edu_level` varchar(16) NOT NULL,
  `is_active` tinyint(1) NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `username` (`username`),
  KEY `idx_role` (`role`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `auth_permission` (
  `id` int NOT NULL AUTO_INCREMENT,
  `name` varchar(255) NOT NULL,
  `content_type_id` int NOT NULL,
  `codename` varchar(100) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `auth_permission_content_type_id_codename_01ab375a_uniq` (`content_type_id`,`codename`),
  CONSTRAINT `auth_permission_content_type_id_2f476e4b_fk_django_co` FOREIGN KEY (`content_type_id`) REFERENCES `django_content_type` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `django_admin_log` (
  `id` int NOT NULL AUTO_INCREMENT,
  `action_time` datetime(6) NOT NULL,
  `object_id` longtext,
  `object_repr` varchar(200) NOT NULL,
  `action_flag` smallint unsigned NOT NULL,
  `change_message` longtext NOT NULL,
  `content_type_id` int DEFAULT NULL,
  `user_id` bigint NOT NULL,
  PRIMARY KEY (`id`),
  KEY `django_admin_log_content_type_id_c4bce8eb_fk_django_co` (`content_type_id`),
  KEY `django_admin_log_user_id_c564eba6_fk_users_id` (`user_id`),
  CONSTRAINT `django_admin_log_content_type_id_c4bce8eb_fk_django_co` FOREIGN KEY (`content_type_id`) REFERENCES `django_content_type` (`id`),
  CONSTRAINT `django_admin_log_user_id_c564eba6_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`),
  CONSTRAINT `django_admin_log_chk_1` CHECK ((`action_flag` >= 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `stage` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `user_id` bigint NOT NULL,
  `grade` varchar(32) NOT NULL,
  `semester` varchar(16) NOT NULL,
  `edu_level` varchar(16) NOT NULL,
  `name` varchar(64) NOT NULL,
  `start_date` date DEFAULT NULL,
  `end_date` date DEFAULT NULL,
  `status` varchar(16) NOT NULL,
  `is_current` tinyint(1) NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  `first_monday` date DEFAULT NULL,
  `active_user` bigint GENERATED ALWAYS AS ((case when (`is_current` = 1) then `user_id` else NULL end)) STORED,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_user_grade_sem` (`user_id`,`grade`,`semester`),
  UNIQUE KEY `uk_pair_stage` (`id`,`user_id`),
  UNIQUE KEY `active_user` (`active_user`),
  KEY `idx_user_current` (`user_id`,`is_current`),
  CONSTRAINT `stage_user_id_50d2de9a_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`),
  CONSTRAINT `ck_stage_dates` CHECK ((`start_date` <= `end_date`)),
  CONSTRAINT `ck_stage_status` CHECK ((`status` in (_utf8mb4'active',_utf8mb4'archived')))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `sys_log` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `user_id` bigint DEFAULT NULL,
  `action` varchar(64) NOT NULL,
  `target_type` varchar(64) NOT NULL,
  `target_id` bigint DEFAULT NULL,
  `ip` varchar(64) NOT NULL,
  `request_id` varchar(64) NOT NULL,
  `detail` json DEFAULT NULL,
  `created_at` datetime(6) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_syslog_request_id` (`request_id`),
  KEY `idx_syslog_user_time` (`user_id`,`created_at`),
  KEY `idx_syslog_action_time` (`action`,`created_at`),
  KEY `idx_syslog_action_ip_time` (`action`,`ip`,`created_at`),
  CONSTRAINT `sys_log_user_id_4b944456_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `user_ai_config` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `user_id` bigint NOT NULL,
  `provider` varchar(32) NOT NULL,
  `model` varchar(64) NOT NULL,
  `api_key_cipher` longtext NOT NULL,
  `key_mask` varchar(32) NOT NULL,
  `is_enabled` tinyint(1) NOT NULL,
  `verify_status` varchar(16) NOT NULL,
  `last_verified_at` datetime(6) DEFAULT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_ai_cfg_user` (`user_id`),
  CONSTRAINT `user_ai_config_user_id_5a4fea73_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `user_setting` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `user_id` bigint NOT NULL,
  `weekly_goal_min` int unsigned NOT NULL,
  `remind_time` time(6) DEFAULT NULL,
  `notify_enabled` tinyint(1) NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `user_id` (`user_id`),
  CONSTRAINT `user_setting_user_id_b42228c4_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`),
  CONSTRAINT `user_setting_chk_1` CHECK ((`weekly_goal_min` >= 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `word_book` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `owner_id` bigint DEFAULT NULL,
  `created_by` bigint DEFAULT NULL,
  `title` varchar(100) NOT NULL,
  `description` varchar(255) NOT NULL,
  `source` varchar(16) NOT NULL,
  `edu_level` varchar(16) NOT NULL,
  `status` smallint unsigned NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_wb_owner_status` (`owner_id`,`status`,`edu_level`),
  KEY `idx_created_by` (`created_by`),
  CONSTRAINT `word_book_created_by_f360b70e_fk_users_id` FOREIGN KEY (`created_by`) REFERENCES `users` (`id`),
  CONSTRAINT `word_book_owner_id_0db9a5f9_fk_users_id` FOREIGN KEY (`owner_id`) REFERENCES `users` (`id`),
  CONSTRAINT `ck_book_status` CHECK ((`status` in (0,1,2))),
  CONSTRAINT `word_book_chk_1` CHECK ((`status` >= 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `wrong_collection` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `user_id` bigint NOT NULL,
  `title` varchar(64) NOT NULL,
  `description` varchar(255) NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_wc_user_title` (`user_id`,`title`),
  UNIQUE KEY `uk_pair_wrong_collection` (`id`,`user_id`),
  KEY `idx_wc_user_time` (`user_id`,`created_at`),
  CONSTRAINT `wrong_collection_user_id_4ef19981_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `ai_call_log` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `user_id` bigint NOT NULL,
  `stage_id` bigint DEFAULT NULL,
  `biz_type` varchar(16) NOT NULL,
  `model` varchar(64) NOT NULL,
  `prompt_tokens` int unsigned NOT NULL,
  `completion_tokens` int unsigned NOT NULL,
  `latency_ms` int unsigned NOT NULL,
  `status` varchar(16) NOT NULL,
  `error_code` varchar(32) DEFAULT NULL,
  `request_id` varchar(64) NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `provider` varchar(32) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_user_biz_status_time` (`user_id`,`biz_type`,`status`,`created_at`),
  KEY `idx_ai_request_id` (`request_id`),
  KEY `idx_stage_time` (`stage_id`,`created_at`),
  KEY `fk_ai_call_log_stage_pair` (`stage_id`,`user_id`),
  CONSTRAINT `ai_call_log_stage_id_e2802349_fk_stage_id` FOREIGN KEY (`stage_id`) REFERENCES `stage` (`id`),
  CONSTRAINT `ai_call_log_user_id_bbc67c5e_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`),
  CONSTRAINT `fk_ai_call_log_stage_pair` FOREIGN KEY (`stage_id`, `user_id`) REFERENCES `stage` (`id`, `user_id`),
  CONSTRAINT `ai_call_log_chk_1` CHECK ((`prompt_tokens` >= 0)),
  CONSTRAINT `ai_call_log_chk_2` CHECK ((`completion_tokens` >= 0)),
  CONSTRAINT `ai_call_log_chk_3` CHECK ((`latency_ms` >= 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `auth_group_permissions` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `group_id` int NOT NULL,
  `permission_id` int NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `auth_group_permissions_group_id_permission_id_0cd325b0_uniq` (`group_id`,`permission_id`),
  KEY `auth_group_permissio_permission_id_84c5c92e_fk_auth_perm` (`permission_id`),
  CONSTRAINT `auth_group_permissio_permission_id_84c5c92e_fk_auth_perm` FOREIGN KEY (`permission_id`) REFERENCES `auth_permission` (`id`),
  CONSTRAINT `auth_group_permissions_group_id_b120cbf9_fk_auth_group_id` FOREIGN KEY (`group_id`) REFERENCES `auth_group` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `check_in` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `user_id` bigint NOT NULL,
  `stage_id` bigint NOT NULL,
  `checkin_date` date NOT NULL,
  `minutes_snapshot` int unsigned NOT NULL,
  `created_at` datetime(6) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_user_date` (`user_id`,`checkin_date`),
  KEY `idx_ci_user_stage` (`user_id`,`stage_id`,`checkin_date`),
  KEY `fk_check_in_stage_pair` (`stage_id`,`user_id`),
  CONSTRAINT `check_in_stage_id_662b5f4d_fk_stage_id` FOREIGN KEY (`stage_id`) REFERENCES `stage` (`id`),
  CONSTRAINT `check_in_user_id_5622394a_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`),
  CONSTRAINT `fk_check_in_stage_pair` FOREIGN KEY (`stage_id`, `user_id`) REFERENCES `stage` (`id`, `user_id`),
  CONSTRAINT `check_in_chk_1` CHECK ((`minutes_snapshot` >= 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `course` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `stage_id` bigint NOT NULL,
  `name` varchar(100) NOT NULL,
  `teacher` varchar(64) NOT NULL,
  `credit` decimal(3,1) NOT NULL,
  `color` varchar(16) NOT NULL,
  `progress` smallint unsigned NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_pair_course` (`id`,`stage_id`),
  KEY `idx_stage_name` (`stage_id`,`name`),
  CONSTRAINT `course_stage_id_dd8a6c92_fk_stage_id` FOREIGN KEY (`stage_id`) REFERENCES `stage` (`id`),
  CONSTRAINT `ck_course_range` CHECK (((`credit` >= 0) and (`progress` <= 100))),
  CONSTRAINT `course_chk_1` CHECK ((`progress` >= 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `goal` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `stage_id` bigint NOT NULL,
  `target_score` int unsigned NOT NULL,
  `weekly_minutes` int unsigned NOT NULL,
  `vocab_goal` int unsigned NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `stage_id` (`stage_id`),
  CONSTRAINT `goal_stage_id_dbfff9bc_fk_stage_id` FOREIGN KEY (`stage_id`) REFERENCES `stage` (`id`),
  CONSTRAINT `goal_chk_1` CHECK ((`target_score` >= 0)),
  CONSTRAINT `goal_chk_2` CHECK ((`weekly_minutes` >= 0)),
  CONSTRAINT `goal_chk_3` CHECK ((`vocab_goal` >= 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `paper` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `user_id` bigint NOT NULL,
  `stage_id` bigint NOT NULL,
  `title` varchar(150) NOT NULL,
  `total_score` int unsigned NOT NULL,
  `score` int unsigned DEFAULT NULL,
  `status` varchar(16) NOT NULL,
  `submitted_at` datetime(6) DEFAULT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_pair_paper` (`id`,`user_id`),
  KEY `idx_user_stage_status` (`user_id`,`stage_id`,`status`),
  KEY `idx_user_created` (`user_id`,`created_at`),
  KEY `fk_paper_stage_pair` (`stage_id`,`user_id`),
  CONSTRAINT `fk_paper_stage_pair` FOREIGN KEY (`stage_id`, `user_id`) REFERENCES `stage` (`id`, `user_id`),
  CONSTRAINT `paper_stage_id_b3e4fc51_fk_stage_id` FOREIGN KEY (`stage_id`) REFERENCES `stage` (`id`),
  CONSTRAINT `paper_user_id_b79e8997_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`),
  CONSTRAINT `ck_paper_range` CHECK (((`score` <= `total_score`) and (`total_score` > 0))),
  CONSTRAINT `ck_paper_status` CHECK ((`status` in (_utf8mb4'draft',_utf8mb4'submitted'))),
  CONSTRAINT `paper_chk_1` CHECK ((`total_score` >= 0)),
  CONSTRAINT `paper_chk_2` CHECK ((`score` >= 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `word` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `book_id` bigint NOT NULL,
  `spelling` varchar(64) NOT NULL,
  `phonetic` varchar(64) NOT NULL,
  `meaning` varchar(255) NOT NULL,
  `example` longtext,
  `created_at` datetime(6) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_book_spelling` (`book_id`,`spelling`),
  CONSTRAINT `word_book_id_9c74c5e4_fk_word_book_id` FOREIGN KEY (`book_id`) REFERENCES `word_book` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `question` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `owner_id` bigint DEFAULT NULL,
  `created_by` bigint DEFAULT NULL,
  `course_id` bigint DEFAULT NULL,
  `chapter` varchar(64) NOT NULL,
  `qtype` varchar(8) NOT NULL,
  `stem` longtext NOT NULL,
  `options` json DEFAULT NULL,
  `answer` longtext NOT NULL,
  `analysis` longtext,
  `difficulty` varchar(8) NOT NULL,
  `edu_level` varchar(16) NOT NULL,
  `status` smallint unsigned NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  `source` varchar(16) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_course_chapter` (`course_id`,`chapter`,`difficulty`),
  KEY `idx_course_type` (`course_id`,`qtype`),
  KEY `idx_q_owner_status` (`owner_id`,`status`,`edu_level`),
  KEY `question_created_by_7137e55f` (`created_by`),
  CONSTRAINT `question_course_id_d8bcc122_fk_course_id` FOREIGN KEY (`course_id`) REFERENCES `course` (`id`),
  CONSTRAINT `question_created_by_7137e55f_fk_users_id` FOREIGN KEY (`created_by`) REFERENCES `users` (`id`),
  CONSTRAINT `question_owner_id_af507692_fk_users_id` FOREIGN KEY (`owner_id`) REFERENCES `users` (`id`),
  CONSTRAINT `ck_question_status` CHECK ((`status` in (0,1,2))),
  CONSTRAINT `ck_question_type` CHECK ((`qtype` in (_utf8mb4'single',_utf8mb4'multiple',_utf8mb4'judge',_utf8mb4'blank',_utf8mb4'essay'))),
  CONSTRAINT `question_chk_1` CHECK ((`status` >= 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `resource` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `course_id` bigint DEFAULT NULL,
  `owner_id` bigint DEFAULT NULL,
  `created_by` bigint DEFAULT NULL,
  `title` varchar(150) NOT NULL,
  `file_type` varchar(32) NOT NULL,
  `file_path` varchar(255) NOT NULL,
  `file_size` bigint NOT NULL,
  `category` varchar(64) NOT NULL,
  `edu_level` varchar(16) NOT NULL,
  `status` smallint unsigned NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_course_created` (`course_id`,`created_at`),
  KEY `idx_res_course_type` (`course_id`,`file_type`),
  KEY `idx_res_owner_status` (`owner_id`,`status`,`edu_level`),
  KEY `resource_created_by_30865d7f` (`created_by`),
  CONSTRAINT `resource_course_id_bdea4a80_fk_course_id` FOREIGN KEY (`course_id`) REFERENCES `course` (`id`),
  CONSTRAINT `resource_created_by_30865d7f_fk_users_id` FOREIGN KEY (`created_by`) REFERENCES `users` (`id`),
  CONSTRAINT `resource_owner_id_835c3c7f_fk_users_id` FOREIGN KEY (`owner_id`) REFERENCES `users` (`id`),
  CONSTRAINT `ck_resource_valid` CHECK (((`file_size` >= 0) and (`status` in (0,1,2)))),
  CONSTRAINT `resource_chk_1` CHECK ((`status` >= 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `schedule_item` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `course_id` bigint NOT NULL,
  `weekday` smallint unsigned NOT NULL,
  `start_time` time(6) NOT NULL,
  `end_time` time(6) NOT NULL,
  `week_start` smallint unsigned NOT NULL,
  `week_end` smallint unsigned NOT NULL,
  `weeks` varchar(64) NOT NULL,
  `location` varchar(100) NOT NULL,
  `created_at` datetime(6) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_course_week` (`course_id`,`weekday`,`start_time`),
  KEY `idx_course_weekrange` (`course_id`,`week_start`,`week_end`),
  CONSTRAINT `schedule_item_course_id_7cac8e81_fk_course_id` FOREIGN KEY (`course_id`) REFERENCES `course` (`id`),
  CONSTRAINT `ck_schedule_day` CHECK ((`weekday` between 1 and 7)),
  CONSTRAINT `ck_schedule_times` CHECK ((`start_time` < `end_time`)),
  CONSTRAINT `ck_schedule_weeks` CHECK (((`week_end` <= 60) and (`week_start` >= 1) and (`week_start` <= `week_end`))),
  CONSTRAINT `schedule_item_chk_1` CHECK ((`weekday` >= 0)),
  CONSTRAINT `schedule_item_chk_2` CHECK ((`week_start` >= 0)),
  CONSTRAINT `schedule_item_chk_3` CHECK ((`week_end` >= 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `task` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `user_id` bigint NOT NULL,
  `stage_id` bigint NOT NULL,
  `course_id` bigint DEFAULT NULL,
  `title` varchar(150) NOT NULL,
  `description` longtext,
  `priority` varchar(8) NOT NULL,
  `due_date` date DEFAULT NULL,
  `status` smallint unsigned NOT NULL,
  `completed_at` datetime(6) DEFAULT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  `version` bigint unsigned NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_pair_task` (`id`,`user_id`,`stage_id`),
  KEY `idx_user_stage_status_due` (`user_id`,`stage_id`,`status`,`due_date`),
  KEY `idx_user_stage_course` (`user_id`,`stage_id`,`course_id`),
  KEY `idx_due` (`user_id`,`due_date`),
  KEY `fk_task_stage_pair` (`stage_id`,`user_id`),
  KEY `fk_task_course_pair` (`course_id`,`stage_id`),
  CONSTRAINT `fk_task_course_pair` FOREIGN KEY (`course_id`, `stage_id`) REFERENCES `course` (`id`, `stage_id`),
  CONSTRAINT `fk_task_stage_pair` FOREIGN KEY (`stage_id`, `user_id`) REFERENCES `stage` (`id`, `user_id`),
  CONSTRAINT `task_course_id_5559635f_fk_course_id` FOREIGN KEY (`course_id`) REFERENCES `course` (`id`),
  CONSTRAINT `task_stage_id_059ed990_fk_stage_id` FOREIGN KEY (`stage_id`) REFERENCES `stage` (`id`),
  CONSTRAINT `task_user_id_270d0bb2_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`),
  CONSTRAINT `ck_task_priority` CHECK ((`priority` in (_utf8mb4'low',_utf8mb4'medium',_utf8mb4'high'))),
  CONSTRAINT `ck_task_status` CHECK ((`status` in (0,1))),
  CONSTRAINT `task_chk_1` CHECK ((`status` >= 0)),
  CONSTRAINT `task_chk_2` CHECK ((`version` >= 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `user_word` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `user_id` bigint NOT NULL,
  `word_id` bigint NOT NULL,
  `mastery` varchar(16) NOT NULL,
  `review_count` int unsigned NOT NULL,
  `correct_count` int unsigned NOT NULL,
  `next_review_at` datetime(6) DEFAULT NULL,
  `last_review_at` datetime(6) DEFAULT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_user_word` (`user_id`,`word_id`),
  UNIQUE KEY `uk_pair_user_word` (`id`,`user_id`),
  KEY `idx_user_mastery_review` (`user_id`,`mastery`,`next_review_at`),
  KEY `user_word_word_id_94e21ecf` (`word_id`),
  CONSTRAINT `user_word_user_id_6dfa5c32_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`),
  CONSTRAINT `user_word_word_id_94e21ecf_fk_word_id` FOREIGN KEY (`word_id`) REFERENCES `word` (`id`),
  CONSTRAINT `ck_review_counts` CHECK ((`correct_count` <= `review_count`)),
  CONSTRAINT `user_word_chk_1` CHECK ((`review_count` >= 0)),
  CONSTRAINT `user_word_chk_2` CHECK ((`correct_count` >= 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `video_record` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `user_id` bigint NOT NULL,
  `stage_id` bigint NOT NULL,
  `course_id` bigint DEFAULT NULL,
  `title` varchar(150) NOT NULL,
  `url` varchar(500) NOT NULL,
  `platform` varchar(32) NOT NULL,
  `progress` smallint unsigned NOT NULL,
  `remark` longtext,
  `duration_min` int unsigned DEFAULT NULL,
  `cover_url` varchar(500) DEFAULT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_vr_user_stage` (`user_id`,`stage_id`),
  KEY `fk_video_record_stage_pair` (`stage_id`,`user_id`),
  KEY `fk_video_record_course_pair` (`course_id`,`stage_id`),
  CONSTRAINT `fk_video_record_course_pair` FOREIGN KEY (`course_id`, `stage_id`) REFERENCES `course` (`id`, `stage_id`),
  CONSTRAINT `fk_video_record_stage_pair` FOREIGN KEY (`stage_id`, `user_id`) REFERENCES `stage` (`id`, `user_id`),
  CONSTRAINT `video_record_course_id_4f6034e7_fk_course_id` FOREIGN KEY (`course_id`) REFERENCES `course` (`id`),
  CONSTRAINT `video_record_stage_id_ad38442b_fk_stage_id` FOREIGN KEY (`stage_id`) REFERENCES `stage` (`id`),
  CONSTRAINT `video_record_user_id_06d977cd_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`),
  CONSTRAINT `ck_video_progress` CHECK ((`progress` <= 100)),
  CONSTRAINT `video_record_chk_1` CHECK ((`progress` >= 0)),
  CONSTRAINT `video_record_chk_2` CHECK ((`duration_min` >= 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `focus_session` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `user_id` bigint NOT NULL,
  `stage_id` bigint NOT NULL,
  `task_id` bigint DEFAULT NULL,
  `start_time` datetime(6) NOT NULL,
  `end_time` datetime(6) DEFAULT NULL,
  `duration_min` int unsigned NOT NULL,
  `status` varchar(16) NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `active_user` bigint GENERATED ALWAYS AS ((case when (`status` in (_utf8mb4'running',_utf8mb4'paused')) then `user_id` else NULL end)) STORED,
  PRIMARY KEY (`id`),
  UNIQUE KEY `active_user` (`active_user`),
  KEY `idx_user_start` (`user_id`,`start_time`),
  KEY `idx_user_stage_start` (`user_id`,`stage_id`,`start_time`),
  KEY `fk_focus_session_stage_pair` (`stage_id`,`user_id`),
  KEY `fk_focus_session_task_pair` (`task_id`,`user_id`,`stage_id`),
  CONSTRAINT `fk_focus_session_stage_pair` FOREIGN KEY (`stage_id`, `user_id`) REFERENCES `stage` (`id`, `user_id`),
  CONSTRAINT `fk_focus_session_task_pair` FOREIGN KEY (`task_id`, `user_id`, `stage_id`) REFERENCES `task` (`id`, `user_id`, `stage_id`),
  CONSTRAINT `focus_session_stage_id_a0318c2b_fk_stage_id` FOREIGN KEY (`stage_id`) REFERENCES `stage` (`id`),
  CONSTRAINT `focus_session_task_id_44fdeb4e_fk_task_id` FOREIGN KEY (`task_id`) REFERENCES `task` (`id`),
  CONSTRAINT `focus_session_user_id_d0ecf790_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`),
  CONSTRAINT `ck_focus_status` CHECK ((`status` in (_utf8mb4'running',_utf8mb4'paused',_utf8mb4'finished',_utf8mb4'abandoned'))),
  CONSTRAINT `ck_focus_times` CHECK ((`end_time` >= `start_time`)),
  CONSTRAINT `focus_session_chk_1` CHECK ((`duration_min` >= 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `paper_question` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `paper_id` bigint NOT NULL,
  `question_id` bigint NOT NULL,
  `score` int unsigned NOT NULL,
  `sort_no` int unsigned NOT NULL,
  `snapshot` json NOT NULL DEFAULT (_utf8mb4'{}'),
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_paper_question` (`paper_id`,`question_id`),
  KEY `idx_paper_no` (`paper_id`,`sort_no`),
  KEY `paper_question_question_id_492f405a` (`question_id`),
  CONSTRAINT `paper_question_paper_id_e201c3f8_fk_paper_id` FOREIGN KEY (`paper_id`) REFERENCES `paper` (`id`),
  CONSTRAINT `paper_question_question_id_492f405a_fk_question_id` FOREIGN KEY (`question_id`) REFERENCES `question` (`id`),
  CONSTRAINT `paper_question_chk_1` CHECK ((`score` >= 0)),
  CONSTRAINT `paper_question_chk_2` CHECK ((`sort_no` >= 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `resource_note` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `resource_id` bigint NOT NULL,
  `page_no` int unsigned NOT NULL,
  `content` longtext NOT NULL,
  `is_key` tinyint(1) NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `color` varchar(16) NOT NULL,
  `from_ai` tinyint(1) NOT NULL,
  `note_type` varchar(16) NOT NULL,
  `rects` json DEFAULT NULL,
  `updated_at` datetime(6) NOT NULL,
  `user_id` bigint NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_res_page` (`resource_id`,`page_no`),
  KEY `idx_note_user_res` (`user_id`,`resource_id`,`page_no`),
  CONSTRAINT `resource_note_resource_id_740f557b_fk_resource_id` FOREIGN KEY (`resource_id`) REFERENCES `resource` (`id`),
  CONSTRAINT `resource_note_user_id_62e87c90_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`),
  CONSTRAINT `ck_note_page` CHECK ((`page_no` >= 1)),
  CONSTRAINT `resource_note_chk_1` CHECK ((`page_no` >= 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `review_log` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `user_word_id` bigint NOT NULL,
  `user_id` bigint NOT NULL,
  `result` varchar(8) NOT NULL,
  `mode` varchar(8) NOT NULL,
  `reviewed_at` datetime(6) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_uw_time` (`user_word_id`,`reviewed_at`),
  KEY `idx_rl_user_time` (`user_id`,`reviewed_at`),
  KEY `fk_review_log_user_word_pair` (`user_word_id`,`user_id`),
  CONSTRAINT `fk_review_log_user_word_pair` FOREIGN KEY (`user_word_id`, `user_id`) REFERENCES `user_word` (`id`, `user_id`),
  CONSTRAINT `review_log_user_id_51e7a7f1_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`),
  CONSTRAINT `review_log_user_word_id_2ce11109_fk_user_word_id` FOREIGN KEY (`user_word_id`) REFERENCES `user_word` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `subtask` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `task_id` bigint NOT NULL,
  `title` varchar(150) NOT NULL,
  `is_done` tinyint(1) NOT NULL,
  `sort_no` int unsigned NOT NULL,
  `created_at` datetime(6) NOT NULL,
  PRIMARY KEY (`id`),
  KEY `idx_task` (`task_id`,`sort_no`),
  CONSTRAINT `subtask_task_id_397fa5c0_fk_task_id` FOREIGN KEY (`task_id`) REFERENCES `task` (`id`),
  CONSTRAINT `subtask_chk_1` CHECK ((`sort_no` >= 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `wrong_book` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `user_id` bigint NOT NULL,
  `question_id` bigint NOT NULL,
  `wrong_count` int unsigned NOT NULL,
  `last_wrong_at` datetime(6) NOT NULL,
  `is_mastered` tinyint(1) NOT NULL,
  `created_at` datetime(6) NOT NULL,
  `updated_at` datetime(6) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_user_question` (`user_id`,`question_id`),
  KEY `idx_user_count` (`user_id`,`wrong_count`),
  KEY `wrong_book_question_id_40be39ca` (`question_id`),
  CONSTRAINT `wrong_book_question_id_40be39ca_fk_question_id` FOREIGN KEY (`question_id`) REFERENCES `question` (`id`),
  CONSTRAINT `wrong_book_user_id_54b1dec7_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`),
  CONSTRAINT `ck_wrong_positive` CHECK ((`wrong_count` > 0)),
  CONSTRAINT `wrong_book_chk_1` CHECK ((`wrong_count` >= 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `wrong_collection_item` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `collection_id` bigint NOT NULL,
  `user_id` bigint NOT NULL,
  `question_id` bigint NOT NULL,
  `created_at` datetime(6) NOT NULL,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_wci_coll_q` (`collection_id`,`question_id`),
  KEY `idx_wci_user_q` (`user_id`,`question_id`),
  KEY `wrong_collection_item_question_id_4967e294` (`question_id`),
  KEY `fk_wrong_collection_item_wrong_collection_pair` (`collection_id`,`user_id`),
  CONSTRAINT `fk_wrong_collection_item_wrong_collection_pair` FOREIGN KEY (`collection_id`, `user_id`) REFERENCES `wrong_collection` (`id`, `user_id`),
  CONSTRAINT `wrong_collection_ite_collection_id_85c26e3c_fk_wrong_col` FOREIGN KEY (`collection_id`) REFERENCES `wrong_collection` (`id`),
  CONSTRAINT `wrong_collection_item_question_id_4967e294_fk_question_id` FOREIGN KEY (`question_id`) REFERENCES `question` (`id`),
  CONSTRAINT `wrong_collection_item_user_id_a38eea9d_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE `answer_record` (
  `id` bigint NOT NULL AUTO_INCREMENT,
  `paper_id` bigint NOT NULL,
  `question_id` bigint NOT NULL,
  `user_id` bigint NOT NULL,
  `user_answer` longtext,
  `is_correct` tinyint(1) DEFAULT NULL,
  `score_got` int unsigned NOT NULL,
  `answered_at` datetime(6) NOT NULL,
  `ai_score` int unsigned DEFAULT NULL,
  `ai_feedback` longtext,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_paper_question_answer` (`paper_id`,`question_id`),
  KEY `idx_ar_user_time` (`user_id`,`answered_at`),
  KEY `answer_record_question_id_79b4b730` (`question_id`),
  KEY `fk_answer_record_paper_pair` (`paper_id`,`user_id`),
  CONSTRAINT `answer_record_paper_id_2cc24d81_fk_paper_id` FOREIGN KEY (`paper_id`) REFERENCES `paper` (`id`),
  CONSTRAINT `answer_record_question_id_79b4b730_fk_question_id` FOREIGN KEY (`question_id`) REFERENCES `question` (`id`),
  CONSTRAINT `answer_record_user_id_a62ecccf_fk_users_id` FOREIGN KEY (`user_id`) REFERENCES `users` (`id`),
  CONSTRAINT `fk_answer_record_paper_pair` FOREIGN KEY (`paper_id`, `user_id`) REFERENCES `paper` (`id`, `user_id`),
  CONSTRAINT `fk_answer_record_paper_question_pair` FOREIGN KEY (`paper_id`, `question_id`) REFERENCES `paper_question` (`paper_id`, `question_id`),
  CONSTRAINT `answer_record_chk_1` CHECK ((`score_got` >= 0)),
  CONSTRAINT `answer_record_chk_2` CHECK ((`ai_score` >= 0))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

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
