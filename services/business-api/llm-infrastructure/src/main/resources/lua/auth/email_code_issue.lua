-- A single cooldown and UTC-day budget across all purposes. Never store email or plaintext code.
local now = tonumber(redis.call('TIME')[1])
local day = math.floor(now / 86400)
local dayKey = KEYS[2] .. ':' .. day
if redis.call('EXISTS', KEYS[1]) == 1 or tonumber(redis.call('GET', dayKey) or '0') >= 10 then
    return 0
end
redis.call('ZREMRANGEBYSCORE', KEYS[4], '-inf', now - 3600)
if redis.call('ZCARD', KEYS[4]) >= 30 then return 0 end
redis.call('ZADD', KEYS[4], now, ARGV[2])
redis.call('EXPIRE', KEYS[4], 3600)
redis.call('SET', KEYS[1], '1', 'EX', 60)
redis.call('INCR', dayKey)
redis.call('EXPIREAT', dayKey, (day + 1) * 86400)
redis.call('HSET', KEYS[3], 'hash', ARGV[1], 'fails', 0)
redis.call('EXPIRE', KEYS[3], 600)
return 1
