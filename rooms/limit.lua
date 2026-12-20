-- Shared token bucket. Only a verified signature may reserve a nonce.
local t = redis.call('TIME')
local now = t[1]*1000 + math.floor(t[2]/1000)
local rate, burst = tonumber(ARGV[1]), tonumber(ARGV[2])
local prior = redis.call('HMGET',KEYS[1],'balance','time')
local balance = math.min(burst,(tonumber(prior[1]) or burst) +
  math.max(0,now-(tonumber(prior[2]) or now))*rate/1000)
if balance < 1 then return 'RATE_LIMITED' end
redis.call('HSET',KEYS[1],'balance',balance-1,'time',now)
redis.call('EXPIRE',KEYS[1],30)
if KEYS[2] then
  if math.abs(now-tonumber(ARGV[3])) > 60000 then return 'UNAUTHORIZED_OWNER' end
  if not redis.call('SET',KEYS[2],'1','NX','EX',125) then return 'REPLAY' end
end
return 'OK'
