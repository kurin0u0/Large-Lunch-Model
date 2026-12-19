-- Negative seconds = retry delay at IP hard limit, 0 = ordinary login, 1 = Turnstile, 2 = Turnstile + audit.
-- Count in-flight attempts before BCrypt. Email pressure alone must never lock the owner out.
local now = tonumber(redis.call('TIME')[1])
for _, key in ipairs(KEYS) do
    redis.call('ZREMRANGEBYSCORE', key, '-inf', now - 900)
end
local ip = redis.call('ZCARD', KEYS[2])
if ip >= 20 then
    local oldest = tonumber(redis.call('ZRANGE', KEYS[2], 0, 0, 'WITHSCORES')[2])
    return -(oldest + 900 - now)
end
local email = redis.call('ZCARD', KEYS[1])
for _, key in ipairs(KEYS) do
    redis.call('ZADD', key, now, ARGV[1])
    redis.call('EXPIRE', key, 900)
end
-- Bound a hot email key to the 20 most recent attempts, and audit at most once per window.
if email >= 20 then redis.call('ZREMRANGEBYRANK', KEYS[1], 0, -21) end
if email >= 19 and redis.call('SET', KEYS[1] .. ':audit', '1', 'EX', 900, 'NX') then return 2 end
if email >= 5 or ip >= 5 then return 1 end
return 0
