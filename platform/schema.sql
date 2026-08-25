-- =====================================================================
-- CV 标注 + 训练中台 数据库 DDL
-- 目标 DB:  MySQL 8.0+
-- 字符集:   utf8mb4 / utf8mb4_unicode_ci
-- 与 ORM:   platform/backend/app/models.py (SQLAlchemy)
--
-- 用法:
--   1) 在容器内：
--      docker compose exec mysql mysql -uroot -proot123 -e "CREATE DATABASE IF NOT EXISTS cv_platform CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
--      Get-Content platform/schema.sql | docker compose exec -T mysql mysql -uroot -proot123 cv_platform
--
--   2) 或直连主机端口（compose 暴露 3307）：
--      mysql -h127.0.0.1 -P3307 -uroot -proot123 cv_platform < platform/schema.sql
-- =====================================================================

SET NAMES utf8mb4;
SET FOREIGN_KEY_CHECKS = 0;

-- ---------------------------------------------------------------------
-- 1) 项目
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS `projects`;
CREATE TABLE `projects` (
  `id`             INT          NOT NULL AUTO_INCREMENT,
  `name`           VARCHAR(128) NOT NULL,
  `type`           VARCHAR(32)  DEFAULT 'detection'   COMMENT 'detection/classification/video_action',
  `description`    TEXT,
  `owner`          VARCHAR(64)  DEFAULT 'anonymous',
  `ls_project_id`  INT          DEFAULT NULL          COMMENT '对应 Label Studio project id',
  `created_at`     DATETIME     DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_project_name` (`name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 2) 数据集
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS `datasets`;
CREATE TABLE `datasets` (
  `id`           INT          NOT NULL AUTO_INCREMENT,
  `project_id`   INT          NOT NULL,
  `name`         VARCHAR(128) NOT NULL,
  `description`  TEXT,
  `image_count`  INT          DEFAULT 0,
  `train_count`  INT          DEFAULT 0,
  `val_count`    INT          DEFAULT 0,
  `status`       VARCHAR(32)  DEFAULT 'ready',
  `created_at`   DATETIME     DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `fk_ds_project` (`project_id`),
  CONSTRAINT `fk_ds_project`
    FOREIGN KEY (`project_id`) REFERENCES `projects`(`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 3) 图像
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS `images`;
CREATE TABLE `images` (
  `id`          INT           NOT NULL AUTO_INCREMENT,
  `dataset_id`  INT           NOT NULL,
  `filename`    VARCHAR(255)  NOT NULL,
  `oss_key`     VARCHAR(512)  NOT NULL                COMMENT 'MinIO 对象 key',
  `width`       INT           DEFAULT 0,
  `height`      INT           DEFAULT 0,
  `sha256`      VARCHAR(64)   DEFAULT '',
  `source`      VARCHAR(32)   DEFAULT 'upload'        COMMENT 'upload/video_extract/imported',
  `split`       VARCHAR(16)   DEFAULT 'none'          COMMENT 'train/val/none',
  `meta`        JSON          DEFAULT NULL,
  `ls_task_id`  INT           DEFAULT NULL            COMMENT '对应 Label Studio task id',
  `created_at`  DATETIME      DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_image_dataset` (`dataset_id`),
  CONSTRAINT `fk_img_dataset`
    FOREIGN KEY (`dataset_id`) REFERENCES `datasets`(`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 4) 标注
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS `annotations`;
CREATE TABLE `annotations` (
  `id`          INT           NOT NULL AUTO_INCREMENT,
  `image_id`    INT           NOT NULL,
  `type`        VARCHAR(32)   DEFAULT 'bbox'          COMMENT 'bbox/polygon/classification/keypoint',
  `class_name`  VARCHAR(64)   NOT NULL,
  `data`        JSON          NOT NULL                COMMENT 'bbox: {cx,cy,w,h,x1,y1,x2,y2} 归一化',
  `source`      VARCHAR(32)   DEFAULT 'manual'        COMMENT 'manual/auto_prelabel/imported',
  `confidence`  FLOAT         DEFAULT 1.0,
  `created_by`  VARCHAR(64)   DEFAULT 'anonymous',
  `created_at`  DATETIME      DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `fk_ann_image` (`image_id`),
  CONSTRAINT `fk_ann_image`
    FOREIGN KEY (`image_id`) REFERENCES `images`(`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 5) 模型注册表
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS `models`;
CREATE TABLE `models` (
  `id`                   INT           NOT NULL AUTO_INCREMENT,
  `project_id`           INT           DEFAULT NULL,
  `name`                 VARCHAR(128)  NOT NULL,
  `version`              VARCHAR(32)   DEFAULT 'v1',
  `framework`            VARCHAR(32)   DEFAULT 'ultralytics',
  `arch`                 VARCHAR(64)   DEFAULT 'yolov8n',
  `task_type`            VARCHAR(32)   DEFAULT 'detection',
  `weight_oss_key`       VARCHAR(512)  DEFAULT '',
  `metrics`              JSON          DEFAULT NULL,
  `parent_train_job_id`  INT           DEFAULT NULL,
  `status`               VARCHAR(16)   DEFAULT 'draft'  COMMENT 'draft/published/archived',
  `created_at`           DATETIME      DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `fk_model_project` (`project_id`),
  CONSTRAINT `fk_model_project`
    FOREIGN KEY (`project_id`) REFERENCES `projects`(`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 6) 训练任务
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS `train_jobs`;
CREATE TABLE `train_jobs` (
  `id`                INT           NOT NULL AUTO_INCREMENT,
  `project_id`        INT           NOT NULL,
  `dataset_id`        INT           DEFAULT NULL,
  `base_model`        VARCHAR(128)  DEFAULT 'yolov8n.pt',
  `hyperparams`       JSON          DEFAULT NULL,
  `status`            VARCHAR(16)   DEFAULT 'pending'  COMMENT 'pending/running/done/failed/cancelled',
  `progress`          FLOAT         DEFAULT 0.0,
  `celery_task_id`    VARCHAR(64)   DEFAULT '',
  `log_oss_key`       VARCHAR(512)  DEFAULT '',
  `output_model_id`   INT           DEFAULT NULL,
  `error_msg`         TEXT,
  `created_at`        DATETIME      DEFAULT CURRENT_TIMESTAMP,
  `started_at`        DATETIME      DEFAULT NULL,
  `finished_at`       DATETIME      DEFAULT NULL,
  PRIMARY KEY (`id`),
  KEY `fk_tj_project` (`project_id`),
  KEY `fk_tj_dataset` (`dataset_id`),
  CONSTRAINT `fk_tj_project`
    FOREIGN KEY (`project_id`) REFERENCES `projects`(`id`) ON DELETE CASCADE,
  CONSTRAINT `fk_tj_dataset`
    FOREIGN KEY (`dataset_id`) REFERENCES `datasets`(`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 7) 推断记录
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS `inference_records`;
CREATE TABLE `inference_records` (
  `id`                  INT           NOT NULL AUTO_INCREMENT,
  `model_id`            INT           DEFAULT NULL,
  `source_type`         VARCHAR(32)   DEFAULT 'image'  COMMENT 'image/video_frame/rtsp',
  `source_ref`          VARCHAR(512)  DEFAULT ''       COMMENT 'URL 或 camera_id',
  `result`              JSON          DEFAULT NULL,
  `score`               FLOAT         DEFAULT 0.0,
  `alert_level`         VARCHAR(16)   DEFAULT 'info'   COMMENT 'info/warn/critical',
  `screenshot_oss_key`  VARCHAR(512)  DEFAULT '',
  `camera_id`           VARCHAR(64)   DEFAULT '',
  `created_at`          DATETIME      DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_inf_time` (`created_at`),
  KEY `idx_inf_cam`  (`camera_id`),
  KEY `fk_inf_model` (`model_id`),
  CONSTRAINT `fk_inf_model`
    FOREIGN KEY (`model_id`) REFERENCES `models`(`id`) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 8) 事件流
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS `events`;
CREATE TABLE `events` (
  `id`          INT           NOT NULL AUTO_INCREMENT,
  `type`        VARCHAR(64)   NOT NULL                 COMMENT 'train.progress / dataset.prelabeled / inference.alert ...',
  `ref_id`      INT           DEFAULT NULL,
  `payload`     JSON          DEFAULT NULL,
  `created_at`  DATETIME      DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_event_type_time` (`type`, `created_at`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 9) 摄像头（可选 · 实时推理）
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS `cameras`;
CREATE TABLE `cameras` (
  `id`             INT           NOT NULL AUTO_INCREMENT,
  `project_id`     INT           DEFAULT NULL,
  `name`           VARCHAR(128)  NOT NULL,
  `rtsp`           VARCHAR(512)  NOT NULL,
  `model_id`       INT           DEFAULT NULL,
  `plugin_name`    VARCHAR(64)   NOT NULL,
  `plugin_config`  JSON          DEFAULT NULL,
  `enabled`        TINYINT       DEFAULT 0             COMMENT '0/1',
  `status`         VARCHAR(32)   DEFAULT 'stopped'     COMMENT 'stopped/connecting/running/error',
  `last_error`     TEXT,
  `frame_count`    INT           DEFAULT 0,
  `last_frame_at`  DATETIME      DEFAULT NULL,
  `created_at`     DATETIME      DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `fk_cam_project` (`project_id`),
  KEY `fk_cam_model`   (`model_id`),
  CONSTRAINT `fk_cam_project`
    FOREIGN KEY (`project_id`) REFERENCES `projects`(`id`) ON DELETE SET NULL,
  CONSTRAINT `fk_cam_model`
    FOREIGN KEY (`model_id`)   REFERENCES `models`(`id`)   ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 10) 推断会话
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS `inference_sessions`;
CREATE TABLE `inference_sessions` (
  `id`           INT       NOT NULL AUTO_INCREMENT,
  `camera_id`    INT       NOT NULL,
  `started_at`   DATETIME  DEFAULT CURRENT_TIMESTAMP,
  `stopped_at`   DATETIME  DEFAULT NULL,
  `alert_count`  INT       DEFAULT 0,
  `frame_count`  INT       DEFAULT 0,
  `note`         TEXT,
  PRIMARY KEY (`id`),
  KEY `fk_sess_cam` (`camera_id`),
  CONSTRAINT `fk_sess_cam`
    FOREIGN KEY (`camera_id`) REFERENCES `cameras`(`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 11) 模型下发目标
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS `distribution_targets`;
CREATE TABLE `distribution_targets` (
  `id`             INT           NOT NULL AUTO_INCREMENT,
  `name`           VARCHAR(128)  NOT NULL,
  `description`    TEXT,
  `base_url`       VARCHAR(512)  NOT NULL              COMMENT '下游平台 base url',
  `push_path`      VARCHAR(255)  DEFAULT '/api/models/receive',
  `auth_type`      VARCHAR(16)   DEFAULT 'none'        COMMENT 'none/bearer/api_key/basic',
  `auth_value`     VARCHAR(512)  DEFAULT '',
  `extra_headers`  JSON          DEFAULT NULL,
  `push_mode`      VARCHAR(16)   DEFAULT 'url'         COMMENT 'url=只发下载URL / file=POST 整个权重文件',
  `enabled`        TINYINT       DEFAULT 1,
  `created_at`     DATETIME      DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  UNIQUE KEY `uk_target_name` (`name`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 12) 下发记录
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS `distributions`;
CREATE TABLE `distributions` (
  `id`               INT           NOT NULL AUTO_INCREMENT,
  `model_id`         INT           NOT NULL,
  `target_id`        INT           NOT NULL,
  `status`           VARCHAR(16)   DEFAULT 'pending'   COMMENT 'pending/success/failed',
  `http_status`      INT           DEFAULT NULL,
  `request_payload`  JSON          DEFAULT NULL,
  `response_text`    TEXT,
  `error_msg`        TEXT,
  `created_at`       DATETIME      DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `fk_dist_model`  (`model_id`),
  KEY `fk_dist_target` (`target_id`),
  CONSTRAINT `fk_dist_model`
    FOREIGN KEY (`model_id`)  REFERENCES `models`(`id`)               ON DELETE CASCADE,
  CONSTRAINT `fk_dist_target`
    FOREIGN KEY (`target_id`) REFERENCES `distribution_targets`(`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ---------------------------------------------------------------------
-- 13) 视频片段（行为识别专用）
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS `video_clips`;
CREATE TABLE `video_clips` (
  `id`             INT           NOT NULL AUTO_INCREMENT,
  `dataset_id`     INT           NOT NULL,
  `video_oss_key`  VARCHAR(512)  NOT NULL,
  `filename`       VARCHAR(255)  DEFAULT '',
  `start_sec`      FLOAT         DEFAULT 0.0,
  `end_sec`        FLOAT         DEFAULT 0.0,
  `label`          VARCHAR(64)   DEFAULT '',
  `fps`            FLOAT         DEFAULT 0.0,
  `width`          INT           DEFAULT 0,
  `height`         INT           DEFAULT 0,
  `split`          VARCHAR(16)   DEFAULT 'none',
  `source`         VARCHAR(32)   DEFAULT 'manual',
  `created_at`     DATETIME      DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY (`id`),
  KEY `idx_clip_dataset` (`dataset_id`),
  CONSTRAINT `fk_clip_dataset`
    FOREIGN KEY (`dataset_id`) REFERENCES `datasets`(`id`) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

SET FOREIGN_KEY_CHECKS = 1;

-- =====================================================================
-- 完成。SHOW TABLES 应当返回 13 张表：
--   annotations, cameras, datasets, distribution_targets, distributions,
--   events, images, inference_records, inference_sessions, models,
--   projects, train_jobs, video_clips
-- =====================================================================

