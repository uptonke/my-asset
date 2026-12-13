-- Run in Supabase Logs Explorer, source Logs, separate <=24h windows.
-- Do not include query strings, authorization headers, raw paths or user IDs.
select count() as requests,
       countIf(toUInt64OrNull(log_attributes['response.headers.content_length']) is not null) as size_observed,
       sum(toUInt64OrZero(log_attributes['response.headers.content_length'])) as observed_bytes
from logs
where source='edge_logs' and log_attributes['request.path'] like '/rest/v1/%';

-- Bounded endpoint labels, method, status. Counts not billing measurements.
select extract(log_attributes['request.path'],'^(/rest/v1/(?:rpc/)?[A-Za-z0-9_]+)') as endpoint,
       log_attributes['request.method'] as method,
       log_attributes['response.status_code'] as status,
       count() as requests,
       countIf(toUInt64OrNull(log_attributes['response.headers.content_length']) is not null) as size_observed,
       sum(toUInt64OrZero(log_attributes['response.headers.content_length'])) as observed_bytes
from logs
where source='edge_logs' and log_attributes['request.path'] like '/rest/v1/%'
group by endpoint,method,status order by requests desc limit 100;
