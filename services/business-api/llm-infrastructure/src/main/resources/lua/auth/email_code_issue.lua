-- One cooldown and UTC-day budget per email + purpose, and one IP window across all purposes.
-- Return the Redis day so a late SMTP failure can refund exactly this reservation.
local now = tonumber(redis.call('TIME')[1])
local day = math.floor(now / 86400)
local dayKey = KEYS[2] .. ':' .. day
if redis.call('EXISTS', KEYS[1]) == 1 or redis.call('SCARD', dayKey) >= 10 then
    return 0
end
redis.call('ZREMRANGEBYSCORE', KEYS[4], '-inf', now - 3600)
if redis.call('ZCARD', KEYS[4]) >= 30 then return 0 end
redis.call('ZADD', KEYS[4], now, ARGV[2])
redis.call('EXPIRE', KEYS[4], 3600)
redis.call('SET', KEYS[1], ARGV[2], 'EX', 60)
redis.call('SADD', dayKey, ARGV[2])
redis.call('EXPIREAT', dayKey, (day + 1) * 86400)
redis.call('HSET', KEYS[3], 'hash', ARGV[1], 'fails', 0, 'reservation', ARGV[2])
redis.call('EXPIRE', KEYS[3], 600)
return day
