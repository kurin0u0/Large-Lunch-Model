-- Count in-flight attempts before expensive BCrypt. A successful login frees its own IP entry.
local now = tonumber(redis.call('TIME')[1])
local maximum = 0
for _, key in ipairs(KEYS) do
    redis.call('ZREMRANGEBYSCORE', key, '-inf', now - 900)
    maximum = math.max(maximum, redis.call('ZCARD', key))
end
if maximum >= 20 then return -1 end
for _, key in ipairs(KEYS) do
    redis.call('ZADD', key, now, ARGV[1])
    redis.call('EXPIRE', key, 900)
end
return maximum
