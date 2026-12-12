-- Run as a trusted DB operator, never as part of app startup.
-- In the same MySQL session set @email and @role first. actor_id=0 denotes a DB operator.
START TRANSACTION;
SET @user_id = NULL;
SELECT id INTO @user_id FROM users
 WHERE email = LOWER(TRIM(@email)) AND status = 'ACTIVE' AND email_verified = TRUE FOR UPDATE;

INSERT INTO user_role (user_id, role_code)
SELECT @user_id, @role FROM DUAL
 WHERE @user_id IS NOT NULL AND @role IN ('ROLE_ADMIN','ROLE_OPERATOR','ROLE_REVIEWER','ROLE_PUBLISHER')
   AND NOT EXISTS (SELECT 1 FROM user_role WHERE user_id = @user_id AND role_code = @role);
SET @granted = ROW_COUNT();

UPDATE auth_session SET revoked_at = UTC_TIMESTAMP(6)
 WHERE @granted = 1 AND user_id = @user_id AND revoked_at IS NULL;
INSERT INTO security_audit (user_id, actor_id, event_type)
SELECT @user_id, 0, CONCAT('GRANT_', @role) FROM DUAL WHERE @granted = 1;
COMMIT;

SELECT @user_id AS user_id, @role AS role_code, @granted AS granted;
SET @user_id = NULL, @role = NULL, @email = NULL, @granted = NULL;
