-- An earlier SMTP attempt can fail after the next code has been sent, or after midnight.
-- Keep IP usage for abuse prevention. Repeated compensation never refunds another attempt.
if redis.call('GET', KEYS[1]) == ARGV[1] then redis.call('DEL', KEYS[1]) end
if redis.call('HGET', KEYS[3], 'reservation') == ARGV[1] then redis.call('DEL', KEYS[3]) end
return redis.call('SREM', KEYS[2], ARGV[1])
