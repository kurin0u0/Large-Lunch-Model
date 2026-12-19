-- One cooldown and UTC-day budget per email + purpose, and one IP window across all purposes.
-- Return the Redis day so a late SMTP failure can refund exactly this reservation.
local now = tonumber(redis.call('TIME')[1])
local day = math.floor(now / 86400)
local dayKey = KEYS[2] .. ':' .. day
-- A negative value is the longest remaining delay among applicable limits.
local cooldown = redis.call('PTTL', KEYS[1])
local delay = cooldown >= 0 and math.max(1, math.ceil(cooldown / 1000)) or 0
if redis.call('SCARD', dayKey) >= 10 then delay = math.max(delay, (day + 1) * 86400 - now) end
redis.call('ZREMRANGEBYSCORE', KEYS[4], '-inf', now - 3600)
if redis.call('ZCARD', KEYS[4]) >= 30 then
    local oldest = tonumber(redis.call('ZRANGE', KEYS[4], 0, 0, 'WITHSCORES')[2])
    delay = math.max(delay, oldest + 3600 - now)
end
if delay > 0 then return -delay end
redis.call('ZADD', KEYS[4], now, ARGV[2])
redis.call('EXPIRE', KEYS[4], 3600)
redis.call('SET', KEYS[1], ARGV[2], 'EX', 60)
redis.call('SADD', dayKey, ARGV[2])
redis.call('EXPIREAT', dayKey, (day + 1) * 86400)
redis.call('HSET', KEYS[3], 'hash', ARGV[1], 'fails', 0, 'reservation', ARGV[2])
redis.call('EXPIRE', KEYS[3], 600)
return day
