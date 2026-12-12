local hash = redis.call('HGET', KEYS[1], 'hash')
if not hash then return -1 end
if hash == ARGV[1] then
    redis.call('DEL', KEYS[1])
    return 1
end
if redis.call('HINCRBY', KEYS[1], 'fails', 1) >= 5 then redis.call('DEL', KEYS[1]) end
return 0
