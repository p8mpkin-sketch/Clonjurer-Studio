# V2 页面与接口对照表

共 156 个 API 方法与路径组合。前端代码直接引用 145 个，其余 11 个逐项列在下方。
这是静态调用表，包含模板下载、图片、日志流和后台轮询。请求体与实际响应由回归测试单独检查。
页面入口见 [V2 功能地图](STUDIO.md#功能地图)。修改接口后运行 `python tools/ui_contract.py` 更新本表。

## 未直接调用

| 接口 | 使用方式 |
| --- | --- |
| `GET /api/v4/archive` | 同步存档兼容接口。工作区使用可跟踪进度的 archive/jobs。 |
| `GET /api/v4/docker` | 旧容器列表。部署中心使用 docker/summary 和 docker/stats。 |
| `GET /api/v4/generate/<int:task_id>/artifact/<int:idx>` | 安装包下载别名，与任务结果的 artifact 共用处理函数。 |
| `GET /api/v4/links` | 旧版扁平列表。短链页按 link-tasks 分组读取。 |
| `GET /api/v4/projects/search` | 项目页在已加载的项目列表中即时过滤名称和说明。 |
| `GET /api/v4/remote/deploys/<int:dep_id>/status` | 按需检查远端状态的独立接口。发布页读取部署记录和日志。 |
| `GET /api/v4/workspaces` | 工作区菜单直接使用 auth/state 返回的空间列表。 |
| `POST /api/tasks/<int:task_id>/share` | 单独的免登录分享接口，V2 工作台仅提供常规预览。 |
| `POST /api/v4/admin/settings/test_ai` | 旧版连通测试。模型设置页使用 v4/ai/test。 |
| `POST /api/v4/ai/batch_repair` | 旧版修复队列。多选修复逐个提交到 playground-repair 并跟踪 jobs。 |
| `POST /api/v4/links` | 旧版直接生成。短链页使用 link-tasks 创建及重试。 |

## 直接调用

| 请求 | 前端文件 | 后端函数 |
| --- | --- | --- |
| `GET /api/ai/config` | [billing.js](../static/v2/features/billing.js) | `ai_config_state` |
| `POST /api/auth/bootstrap` | [account.js](../static/v2/features/account.js) | `auth_bootstrap` |
| `GET /api/auth/captcha` | [account.js](../static/v2/features/account.js) | `auth_captcha` |
| `GET /api/auth/invite/<token>` | [account.js](../static/v2/features/account.js) | `auth_invite_info` |
| `POST /api/auth/invite/<token>` | [account.js](../static/v2/features/account.js) | `auth_invite_accept` |
| `POST /api/auth/login` | [account.js](../static/v2/features/account.js) | `auth_login` |
| `POST /api/auth/logout` | [account.js](../static/v2/features/account.js) | `auth_logout` |
| `GET /api/auth/state` | [data.js](../static/v2/features/data.js)、[workspace.js](../static/v2/features/workspace.js) | `auth_state` |
| `GET /api/batches` | [data.js](../static/v2/features/data.js) | `list_batches` |
| `POST /api/batches` | [app.js](../static/studio/app.js)、[creation.js](../static/v2/features/creation.js) | `create_batch` |
| `POST /api/cache/clear` | [monitor.js](../static/v2/features/monitor.js) | `clear_cache` |
| `GET /api/download/<int:task_id>` | [creation.js](../static/v2/features/creation.js)、[studio.html](../templates/studio.html)、[deck.html](../templates/studio/deck.html)、[result.html](../templates/studio/result.html) | `download_zip` |
| `GET /api/export_all` | [creation.js](../static/v2/features/creation.js) | `export_all` |
| `POST /api/pool/restart` | [monitor.js](../static/v2/features/monitor.js) | `pool_restart` |
| `GET /api/projects/<int:project_id>/llm-usage` | [billing.js](../static/v2/features/billing.js) | `project_llm_usage` |
| `POST /api/scheduler/pause` | [app.js](../static/studio/app.js)、[monitor.js](../static/v2/features/monitor.js) | `scheduler_pause` |
| `POST /api/scheduler/resume` | [app.js](../static/studio/app.js)、[monitor.js](../static/v2/features/monitor.js) | `scheduler_resume` |
| `GET /api/stream_logs` | [logs.js](../static/v2/features/logs.js) | `stream_logs` |
| `GET /api/studio/history` | [versions.js](../static/studio/versions.js) | `versions` |
| `DELETE /api/studio/history/<int:version>` | [versions.js](../static/studio/versions.js) | `remove_version` |
| `GET /api/studio/history/<int:version>/<kind>` | [versions.html](../templates/studio/versions.html) | `snapshot_file` |
| `GET /api/studio/history/export` | [versions.html](../templates/studio/versions.html) | `bundle` |
| `GET /api/studio/tasks` | [app.js](../static/studio/app.js) | `studio_tasks` |
| `GET /api/tasks` | [data.js](../static/v2/features/data.js) | `list_tasks` |
| `DELETE /api/tasks/<int:task_id>` | [app.js](../static/studio/app.js) | `delete_task` |
| `GET /api/tasks/<int:task_id>` | [app.js](../static/studio/app.js)、[result.js](../static/studio/result.js)、[data.js](../static/v2/features/data.js)、[inspection.js](../static/v2/features/inspection.js)、[platform.js](../static/v2/platform.js) | `task_detail` |
| `PATCH /api/tasks/<int:task_id>` | [app.js](../static/studio/app.js)、[projects.js](../static/v2/features/projects.js) | `update_task_meta` |
| `POST /api/tasks/<int:task_id>/ai_repair` | [inspection.js](../static/v2/features/inspection.js) | `trigger_ai_repair` |
| `GET /api/tasks/<int:task_id>/ai_report` | [inspection.js](../static/v2/features/inspection.js)、[workspace.js](../static/v2/features/workspace.js) | `ai_report` |
| `GET /api/tasks/<int:task_id>/artifact/<int:idx>` | [result.html](../templates/studio/result.html)、[matrix.html](../templates/v2/matrix.html) | `api_task_artifact` |
| `GET /api/tasks/<int:task_id>/assets` | [assets.js](../static/v2/features/assets.js) | `task_assets` |
| `GET /api/tasks/<int:task_id>/diff_regions` | [result.js](../static/studio/result.js)、[details.js](../static/v2/features/details.js) | `task_diff_regions` |
| `POST /api/tasks/<int:task_id>/docker/<action>` | [deploy.js](../static/v2/features/deploy.js)、[projects.js](../static/v2/features/projects.js)、[workspace.js](../static/v2/features/workspace.js) | `v4_docker_task_action` |
| `GET /api/tasks/<int:task_id>/file` | [assets.js](../static/v2/features/assets.js)、[details.js](../static/v2/features/details.js) | `task_file` |
| `GET /api/tasks/<int:task_id>/live_code` | [preview.js](../static/v2/preview.js) | `task_live_code` |
| `GET /api/tasks/<int:task_id>/mock` | [assets.js](../static/v2/features/assets.js)、[mock.js](../static/v2/features/mock.js) | `get_mock` |
| `POST /api/tasks/<int:task_id>/mock` | [assets.js](../static/v2/features/assets.js)、[mock.js](../static/v2/features/mock.js) | `save_mock` |
| `DELETE /api/tasks/<int:task_id>/mock/<int:index>` | [mock.js](../static/v2/features/mock.js) | `delete_mock` |
| `GET /api/tasks/<int:task_id>/patch` | [inspection.js](../static/v2/features/inspection.js) | `get_patch` |
| `POST /api/tasks/<int:task_id>/patch` | [inspection.js](../static/v2/features/inspection.js) | `post_patch` |
| `POST /api/tasks/<int:task_id>/rebuild` | [result.js](../static/studio/result.js)、[creation.js](../static/v2/features/creation.js) | `rebuild_task` |
| `GET /api/tasks/<int:task_id>/screenshots/<img_type>` | [shared.js](../static/studio/shared.js)、[inspector.html](../templates/v2/inspector.html)、[repair.html](../templates/v2/repair.html) | `task_screenshot` |
| `GET /api/tasks/<int:task_id>/structure` | [assets.js](../static/v2/features/assets.js) | `task_structure` |
| `GET /api/tasks/<int:task_id>/thumb/<img_type>` | [shared.js](../static/studio/shared.js)、[local.html](../templates/v2/local.html) | `task_thumb` |
| `GET /api/tasks/<int:task_id>/tokens` | [billing.js](../static/v2/features/billing.js) | `task_tokens` |
| `POST /api/tasks/batch/delete` | [projects.js](../static/v2/features/projects.js) | `batch_delete_tasks` |
| `POST /api/tasks/batch/move` | [projects.js](../static/v2/features/projects.js) | `batch_move_tasks` |
| `POST /api/tasks/batch/rebuild` | [creation.js](../static/v2/features/creation.js) | `batch_rebuild_tasks` |
| `GET /api/telemetry` | [app.js](../static/studio/app.js)、[data.js](../static/v2/features/data.js) | `telemetry` |
| `GET /api/ui-version` | [platform.js](../static/v2/platform.js) | `ui_version` |
| `GET /api/usage/tokens` | [billing.js](../static/v2/features/billing.js) | `usage_tokens` |
| `GET /api/v4/admin/audit/export` | [settings.html](../templates/v2/settings.html) | `v4_audit_export` |
| `POST /api/v4/admin/audit/purge` | [preferences.js](../static/v2/features/preferences.js) | `v4_audit_purge` |
| `GET /api/v4/admin/config-limits` | [preferences.js](../static/v2/features/preferences.js) | `v4_config_limits` |
| `GET /api/v4/admin/image-provider` | [artwork.js](../static/v2/features/artwork.js) | `image_provider` |
| `PUT /api/v4/admin/image-provider` | [artwork.js](../static/v2/features/artwork.js) | `image_provider` |
| `PUT /api/v4/admin/llm-pricing` | [billing.js](../static/v2/features/billing.js) | `v4_llm_pricing_put` |
| `GET /api/v4/admin/settings` | [preferences.js](../static/v2/features/preferences.js) | `v4_settings_get` |
| `PUT /api/v4/admin/settings` | [preferences.js](../static/v2/features/preferences.js) | `v4_settings_put` |
| `POST /api/v4/admin/settings/reset` | [preferences.js](../static/v2/features/preferences.js) | `v4_settings_reset` |
| `GET /api/v4/admin/settings/reveal-key` | [preferences.js](../static/v2/features/preferences.js) | `v4_settings_reveal_key` |
| `GET /api/v4/admin/storage` | [data.js](../static/v2/features/data.js) | `v4_storage` |
| `POST /api/v4/admin/storage/prune_exports` | [data.js](../static/v2/features/data.js) | `v4_prune_exports` |
| `GET /api/v4/admin/workspaces` | [preferences.js](../static/v2/features/preferences.js) | `v4_admin_workspaces` |
| `PATCH /api/v4/admin/workspaces/<int:wid>` | [preferences.js](../static/v2/features/preferences.js) | `v4_admin_workspace_plan` |
| `GET /api/v4/ai/jobs` | [reviews.js](../static/v2/features/reviews.js) | `v4_ai_jobs` |
| `POST /api/v4/ai/mock-generate` | [mock.js](../static/v2/features/mock.js) | `v4_ai_mock_generate` |
| `GET /api/v4/ai/models` | [preferences.js](../static/v2/features/preferences.js) | `v4_ai_models` |
| `POST /api/v4/ai/playground-repair` | [result.js](../static/studio/result.js)、[reviews.js](../static/v2/features/reviews.js) | `v4_ai_playground_repair` |
| `GET /api/v4/ai/providers` | [preferences.js](../static/v2/features/preferences.js) | `v4_ai_providers` |
| `GET /api/v4/ai/repairs` | [inspection.js](../static/v2/features/inspection.js) | `v4_ai_repairs` |
| `POST /api/v4/ai/test` | [preferences.js](../static/v2/features/preferences.js) | `v4_ai_test` |
| `POST /api/v4/archive/import` | [workspace.js](../static/v2/features/workspace.js) | `v4_archive_import` |
| `GET /api/v4/archive/jobs` | [workspace.js](../static/v2/features/workspace.js) | `v4_archive_jobs` |
| `POST /api/v4/archive/jobs` | [workspace.js](../static/v2/features/workspace.js) | `v4_archive_job_create` |
| `DELETE /api/v4/archive/jobs/<job_id>` | [workspace.js](../static/v2/features/workspace.js) | `v4_archive_job_cancel` |
| `GET /api/v4/archive/jobs/<job_id>/download` | [workspace.js](../static/v2/features/workspace.js) | `v4_archive_job_download` |
| `GET /api/v4/audit` | [audit.js](../static/v2/features/audit.js) | `v4_audit` |
| `GET /api/v4/audit/<int:entry_id>` | [audit.js](../static/v2/features/audit.js) | `v4_audit_entry` |
| `GET /api/v4/audit/export` | [audit.html](../templates/v2/audit.html) | `v4_audit_export_ws` |
| `GET /api/v4/audit/stats` | [audit.js](../static/v2/features/audit.js) | `v4_audit_stats` |
| `GET /api/v4/docker/<int:task_id>/logs` | [deploy.js](../static/v2/features/deploy.js) | `v4_docker_logs` |
| `POST /api/v4/docker/batch` | [deploy.js](../static/v2/features/deploy.js) | `v4_docker_batch` |
| `GET /api/v4/docker/stats` | [deploy.js](../static/v2/features/deploy.js) | `v4_docker_stats` |
| `GET /api/v4/docker/summary` | [deploy.js](../static/v2/features/deploy.js) | `v4_docker_summary` |
| `POST /api/v4/generate` | [creation.js](../static/v2/features/creation.js) | `api_v4_generate` |
| `GET /api/v4/generate/<int:task_id>/image` | [studio.html](../templates/studio.html)、[deck.html](../templates/studio/deck.html)、[artwork.html](../templates/v2/artwork.html)、[matrix.html](../templates/v2/matrix.html) | `generated_image` |
| `GET /api/v4/generate/<int:task_id>/report` | [result.html](../templates/studio/result.html)、[creation-record.html](../templates/v2/creation-record.html)、[inspector.html](../templates/v2/inspector.html) | `api_v4_generate_report` |
| `POST /api/v4/generate/intent` | [artwork.js](../static/v2/features/artwork.js) | `generation_intent` |
| `POST /api/v4/invites` | [account.js](../static/v2/features/account.js) | `v4_invite_create` |
| `DELETE /api/v4/invites/<int:invite_id>` | [account.js](../static/v2/features/account.js) | `v4_invite_revoke` |
| `GET /api/v4/link-tasks` | [links.js](../static/v2/features/links.js) | `v4_link_tasks` |
| `POST /api/v4/link-tasks` | [links.js](../static/v2/features/links.js) | `v4_link_task_create` |
| `DELETE /api/v4/link-tasks/<int:task_row_id>` | [links.js](../static/v2/features/links.js) | `v4_link_task_delete` |
| `GET /api/v4/link-tasks/<int:task_row_id>` | [links.js](../static/v2/features/links.js) | `v4_link_task_detail` |
| `PATCH /api/v4/link-tasks/<int:task_row_id>` | [links.js](../static/v2/features/links.js) | `v4_link_task_update` |
| `GET /api/v4/link-tasks/<int:task_row_id>/export` | [links.html](../templates/v2/links.html) | `v4_link_task_export` |
| `POST /api/v4/link-tasks/<int:task_row_id>/generate` | [links.js](../static/v2/features/links.js) | `v4_link_task_generate` |
| `DELETE /api/v4/links/<int:link_id>` | [links.js](../static/v2/features/links.js) | `v4_link_delete` |
| `GET /api/v4/links/providers` | [links.js](../static/v2/features/links.js) | `v4_link_providers` |
| `GET /api/v4/live` | [monitor.js](../static/v2/features/monitor.js) | `v4_live` |
| `GET /api/v4/llm-pricing` | [billing.js](../static/v2/features/billing.js) | `v4_llm_pricing_get` |
| `GET /api/v4/projects` | [app.js](../static/studio/app.js)、[projects.js](../static/v2/features/projects.js) | `v4_projects` |
| `POST /api/v4/projects` | [app.js](../static/studio/app.js)、[projects.js](../static/v2/features/projects.js) | `v4_project_create` |
| `DELETE /api/v4/projects/<int:project_id>` | [projects.js](../static/v2/features/projects.js) | `v4_project_delete` |
| `PATCH /api/v4/projects/<int:project_id>` | [app.js](../static/studio/app.js)、[platform.js](../static/v2/platform.js) | `v4_project_update` |
| `GET /api/v4/projects/<int:project_id>/export` | [workspace.js](../static/v2/features/workspace.js) | `v4_project_export` |
| `GET /api/v4/remote/deploys` | [publish.js](../static/v2/features/publish.js) | `v4_remote_list` |
| `POST /api/v4/remote/deploys` | [publish.js](../static/v2/features/publish.js) | `v4_remote_create` |
| `DELETE /api/v4/remote/deploys/<int:dep_id>` | [publish.js](../static/v2/features/publish.js) | `v4_remote_delete` |
| `GET /api/v4/remote/deploys/<int:dep_id>` | [publish.js](../static/v2/features/publish.js) | `v4_remote_detail` |
| `PATCH /api/v4/remote/deploys/<int:dep_id>` | [publish.js](../static/v2/features/publish.js) | `v4_remote_update` |
| `POST /api/v4/remote/deploys/<int:dep_id>/<action>` | [publish.js](../static/v2/features/publish.js) | `v4_remote_action` |
| `POST /api/v4/remote/deploys/<int:dep_id>/deploy` | [publish.js](../static/v2/features/publish.js) | `v4_remote_deploy` |
| `GET /api/v4/remote/deploys/<int:dep_id>/logs` | [publish.js](../static/v2/features/publish.js) | `v4_remote_logs` |
| `POST /api/v4/remote/test-connection` | [publish.js](../static/v2/features/publish.js) | `v4_remote_test_connection` |
| `GET /api/v4/schedules` | [plans.js](../static/studio/plans.js)、[schedules.js](../static/v2/features/schedules.js) | `v4_schedules` |
| `POST /api/v4/schedules` | [plans.js](../static/studio/plans.js)、[schedules.js](../static/v2/features/schedules.js) | `v4_schedule_create` |
| `DELETE /api/v4/schedules/<int:schedule_id>` | [plans.js](../static/studio/plans.js)、[schedules.js](../static/v2/features/schedules.js) | `v4_schedule_delete` |
| `PATCH /api/v4/schedules/<int:schedule_id>` | [plans.js](../static/studio/plans.js)、[schedules.js](../static/v2/features/schedules.js) | `v4_schedule_update` |
| `POST /api/v4/schedules/<int:schedule_id>/run` | [plans.js](../static/studio/plans.js)、[schedules.js](../static/v2/features/schedules.js) | `v4_schedule_run` |
| `POST /api/v4/schedules/<int:schedule_id>/test-notify` | [schedules.js](../static/v2/features/schedules.js) | `v4_schedule_test_notify` |
| `GET /api/v4/studio/<int:task_id>/files/<int:index>` | [studio4.js](../static/v2/features/studio4.js) | `studio_file` |
| `GET /api/v4/studio/catalog` | [studio4.js](../static/v2/features/studio4.js) | `studio_catalog` |
| `POST /api/v4/studio/create` | [studio4.js](../static/v2/features/studio4.js) | `studio_create` |
| `POST /api/v4/studio/plan` | [studio4.js](../static/v2/features/studio4.js) | `studio_plan` |
| `GET /api/v4/theme` | [account.js](../static/v2/features/account.js) | `v4_theme_get` |
| `PUT /api/v4/theme` | [account.js](../static/v2/features/account.js) | `v4_theme_put` |
| `GET /api/v4/usage` | [account.js](../static/v2/features/account.js) | `v4_usage` |
| `GET /api/v4/users` | [people.js](../static/v2/features/people.js) | `v4_users` |
| `POST /api/v4/users` | [people.js](../static/v2/features/people.js) | `v4_user_create` |
| `DELETE /api/v4/users/<int:user_id>` | [people.js](../static/v2/features/people.js) | `v4_user_delete` |
| `GET /api/v4/users/<int:user_id>` | [people.js](../static/v2/features/people.js) | `v4_user_detail` |
| `PATCH /api/v4/users/<int:user_id>` | [account.js](../static/v2/features/account.js)、[people.js](../static/v2/features/people.js) | `v4_user_update` |
| `POST /api/v4/users/<int:user_id>/<op>` | [people.js](../static/v2/features/people.js) | `v4_user_action` |
| `POST /api/v4/users/bulk` | [people.js](../static/v2/features/people.js) | `v4_users_bulk` |
| `GET /api/v4/users/export` | [members.html](../templates/v2/members.html) | `v4_users_export` |
| `GET /api/v4/users/llm-usage` | [billing.js](../static/v2/features/billing.js)、[people.js](../static/v2/features/people.js) | `v4_users_llm_usage` |
| `GET /api/v4/workspace/llm-budget` | [billing.js](../static/v2/features/billing.js) | `v4_llm_budget_get` |
| `PUT /api/v4/workspace/llm-budget` | [billing.js](../static/v2/features/billing.js) | `v4_llm_budget_put` |
| `GET /api/v4/workspace/llm-usage` | [billing.js](../static/v2/features/billing.js) | `v4_llm_usage` |
| `PATCH /api/v4/workspace/settings` | [account.js](../static/v2/features/account.js) | `v4_workspace_update` |
| `POST /api/v4/workspaces` | [account.js](../static/v2/features/account.js) | `v4_workspace_create` |
| `POST /api/v4/workspaces/leave` | [account.js](../static/v2/features/account.js) | `v4_workspace_leave` |
| `POST /api/v4/workspaces/switch` | [account.js](../static/v2/features/account.js) | `v4_workspace_switch` |
