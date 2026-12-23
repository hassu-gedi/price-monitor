-- name: history
WITH RECURSIVE months(m) AS (
  SELECT %(start)s::date
  UNION ALL
  SELECT (m + interval '1 month')::date FROM months WHERE m < %(end)s::date
)
SELECT to_char(months.m,'YYYY-MM') AS month, p.price, p.priceflag, p.obs_id,
       CASE WHEN p.obs_id IS NULL THEN 'missing' ELSE 'ok' END AS status
FROM months
LEFT JOIN v_price p ON p.obs_month = months.m AND p.market_id = %(market)s
     AND p.commodity_id = %(commodity)s AND p.unit = %(unit)s AND p.pricetype = %(pricetype)s
     AND p.currency = %(currency)s AND p.priceflag = ANY(%(flags)s)
ORDER BY months.m;

-- name: compare
WITH s AS (
  SELECT * FROM v_price
  WHERE commodity_id = %(commodity)s AND unit = %(unit)s AND pricetype = %(pricetype)s
    AND currency = %(currency)s AND priceflag = ANY(%(flags)s)
    AND obs_month BETWEEN %(start)s AND %(end)s
)
SELECT to_char(a.obs_month,'YYYY-MM') AS month, a.price AS first_price, b.price AS second_price,
       a.price - b.price AS difference, a.priceflag AS first_flag, b.priceflag AS second_flag,
       a.obs_id AS first_obs, b.obs_id AS second_obs
FROM s a JOIN s b ON a.obs_month = b.obs_month
WHERE a.market_id = %(market_a)s AND b.market_id = %(market_b)s
ORDER BY a.obs_month;

-- name: compare_excluded
WITH RECURSIVE months(m) AS (
  SELECT %(start)s::date
  UNION ALL
  SELECT (m + interval '1 month')::date FROM months WHERE m < %(end)s::date
), s AS (
  SELECT market_id, obs_month FROM v_price
  WHERE commodity_id = %(commodity)s AND unit = %(unit)s AND pricetype = %(pricetype)s
    AND currency = %(currency)s AND priceflag = ANY(%(flags)s)
)
SELECT to_char(m,'YYYY-MM') AS excluded_month FROM (
  SELECT m FROM months
  EXCEPT
  (SELECT obs_month FROM s WHERE market_id = %(market_a)s
   INTERSECT
   SELECT obs_month FROM s WHERE market_id = %(market_b)s)
) x ORDER BY m;

-- name: changes
WITH s AS (
  SELECT market, market_id, obs_month, price, priceflag, obs_id,
         LAG(obs_month) OVER w AS prev_month, LAG(price) OVER w AS prev_price,
         LAG(obs_id) OVER w AS prev_obs
  FROM v_price
  WHERE market_id = ANY(%(markets)s) AND commodity_id = %(commodity)s AND unit = %(unit)s
    AND pricetype = %(pricetype)s AND currency = %(currency)s AND priceflag = ANY(%(flags)s)
    AND obs_month BETWEEN %(start)s AND %(end)s
  WINDOW w AS (PARTITION BY market_id ORDER BY obs_month)
)
SELECT market, to_char(prev_month,'YYYY-MM') AS from_month, to_char(obs_month,'YYYY-MM') AS to_month,
       prev_price, price, price - prev_price AS change,
       round(100 * (price - prev_price) / prev_price, 2) AS pct, priceflag, prev_obs, obs_id
FROM s
WHERE prev_month = (obs_month - interval '1 month')::date
  AND abs(price - prev_price) * 100 >= %(threshold)s * prev_price
ORDER BY market, obs_month;

-- name: coverage
SELECT m.market_id, m.name AS market,
       count(DISTINCT p.obs_month) AS months_with_price,
       count(DISTINCT p.obs_month) FILTER (WHERE p.priceflag = 'actual') AS actual,
       count(DISTINCT p.obs_month) FILTER (WHERE p.priceflag = 'aggregate') AS aggregate,
       count(DISTINCT p.obs_month) FILTER (WHERE p.priceflag = 'actual,aggregate') AS actual_aggregate
FROM market m
LEFT JOIN v_price p ON p.market_id = m.market_id AND p.commodity_id = %(commodity)s
     AND p.unit = %(unit)s AND p.pricetype = %(pricetype)s AND p.currency = %(currency)s
     AND p.priceflag = ANY(%(flags)s) AND p.obs_month BETWEEN %(start)s AND %(end)s
WHERE m.market_id IN (SELECT market_id FROM market WHERE admin1 = %(area)s)
GROUP BY m.market_id, m.name
ORDER BY months_with_price DESC, m.name;

-- name: rule
-- Group A4: first month with both prices after each run of months with at least one missing.
WITH RECURSIVE months(m) AS (
  SELECT %(start)s::date
  UNION ALL
  SELECT (m + interval '1 month')::date FROM months WHERE m < %(end)s::date
), s AS (
  SELECT market_id, obs_month, price, priceflag, obs_id FROM v_price
  WHERE commodity_id = %(commodity)s AND unit = %(unit)s AND pricetype = %(pricetype)s
    AND currency = %(currency)s AND priceflag = ANY(%(flags)s)
), paired AS (
  SELECT months.m, a.price AS a_price, b.price AS b_price, a.obs_id AS a_obs, b.obs_id AS b_obs,
         a.priceflag AS a_flag, b.priceflag AS b_flag,
         (a.obs_id IS NOT NULL AND b.obs_id IS NOT NULL) AS has_both
  FROM months
  LEFT JOIN s a ON a.obs_month = months.m AND a.market_id = %(market_a)s
  LEFT JOIN s b ON b.obs_month = months.m AND b.market_id = %(market_b)s
), marked AS (
  SELECT *, LAG(has_both) OVER (ORDER BY m) AS previous_has_both,
         count(*) FILTER (WHERE has_both) OVER (ORDER BY m) AS completed_before
  FROM paired
), runs AS (
  SELECT completed_before AS run_key, min(m) AS run_start, max(m) AS run_end,
         string_agg(to_char(m,'YYYY-MM') || ' ' ||
                    CASE WHEN a_obs IS NULL AND b_obs IS NULL THEN '(both missing)'
                         WHEN a_obs IS NULL THEN '(first market missing)'
                         ELSE '(second market missing)' END, ', ' ORDER BY m) AS missing_detail
  FROM marked WHERE NOT has_both GROUP BY completed_before
)
SELECT (SELECT name FROM market WHERE market_id = %(market_a)s) AS first_market,
       (SELECT name FROM market WHERE market_id = %(market_b)s) AS second_market,
       to_char(k.m,'YYYY-MM') AS first_complete_month,
       to_char(r.run_start,'YYYY-MM') AS run_start, to_char(r.run_end,'YYYY-MM') AS run_end,
       r.missing_detail, k.a_price AS first_price, k.b_price AS second_price,
       k.a_flag AS first_flag, k.b_flag AS second_flag, k.a_obs AS first_obs, k.b_obs AS second_obs
FROM marked k JOIN runs r ON r.run_key = k.completed_before - 1
WHERE k.has_both AND k.previous_has_both IS FALSE
ORDER BY k.m;
