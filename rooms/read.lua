local t = redis.call('TIME')
local now = t[1]*1000 + math.floor(t[2]/1000)
return {now,redis.call('GET',KEYS[1]) or ''}
