-- Optimistic compare-and-swap. Only one revision can advance a room.
local old = redis.call('GET',KEYS[1]) or ''
if old ~= ARGV[1] then return 0 end
redis.call('SET',KEYS[1],ARGV[2])
if ARGV[4] == 'review' or ARGV[4] == 'owned' then
  redis.call('ZREM','game_timeouts',ARGV[3])
  redis.call('EXPIRE',KEYS[1],tonumber(ARGV[7]) or 86400)
elseif ARGV[4] == 'closed' then
  redis.call('ZREM','game_timeouts',ARGV[3])
  redis.call('ZADD','pending_archive',ARGV[5],ARGV[3])
else
  redis.call('ZADD','game_timeouts',ARGV[4],ARGV[3])
end
if ARGV[6] ~= '' then redis.call('SET',KEYS[2],ARGV[6],'EX',7500) end
return 1
