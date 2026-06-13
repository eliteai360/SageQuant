-- ============================================================
-- SageQuant DuckDB Schema
-- 日频量化数据库，存储6个数据源的标准化数据
-- ============================================================

-- 1. 股票基础信息
CREATE TABLE IF NOT EXISTS stock_info (
    code        VARCHAR PRIMARY KEY,
    name        VARCHAR,
    exchange    VARCHAR,
    industry    VARCHAR,
    list_date   DATE,
    is_st       BOOLEAN DEFAULT FALSE,
    updated_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- 2. 日线行情 (mootdx + 腾讯)
CREATE TABLE IF NOT EXISTS daily_kline (
    code        VARCHAR NOT NULL,
    trade_date  DATE NOT NULL,
    open        DOUBLE,
    high        DOUBLE,
    low         DOUBLE,
    close       DOUBLE,
    pre_close   DOUBLE,
    volume      DOUBLE,
    amount      DOUBLE,
    amplitude   DOUBLE,
    change_pct  DOUBLE,
    turnover    DOUBLE,
    pe_ttm      DOUBLE,
    pe_static   DOUBLE,
    pb          DOUBLE,
    mcap        DOUBLE,
    float_mcap  DOUBLE,
    PRIMARY KEY (code, trade_date)
);
CREATE INDEX IF NOT EXISTS idx_kline_date ON daily_kline(trade_date);

-- 3. 财务快照 (mootdx finance, 季频)
CREATE TABLE IF NOT EXISTS finance_quarterly (
    code            VARCHAR NOT NULL,
    report_date     DATE NOT NULL,
    eps             DOUBLE,
    bvps            DOUBLE,
    roe             DOUBLE,
    net_profit      DOUBLE,
    revenue         DOUBLE,
    gross_margin    DOUBLE,
    net_margin      DOUBLE,
    debt_ratio      DOUBLE,
    total_shares    DOUBLE,
    float_shares    DOUBLE,
    PRIMARY KEY (code, report_date)
);

-- 4. 机构一致预期 (akshare)
CREATE TABLE IF NOT EXISTS analyst_forecast (
    code            VARCHAR NOT NULL,
    forecast_year   INTEGER NOT NULL,
    trade_date      DATE NOT NULL,
    analyst_count   INTEGER,
    eps_min         DOUBLE,
    eps_avg         DOUBLE,
    eps_max         DOUBLE,
    eps_industry    DOUBLE,
    PRIMARY KEY (code, forecast_year, trade_date)
);

-- 5. 北向资金 (同花顺 hsgtApi)
CREATE TABLE IF NOT EXISTS northbound_daily (
    trade_date  DATE PRIMARY KEY,
    hgt_buy     DOUBLE,
    hgt_sell    DOUBLE,
    hgt_net     DOUBLE,
    sgt_buy     DOUBLE,
    sgt_sell    DOUBLE,
    sgt_net     DOUBLE,
    total_net   DOUBLE
);

-- 6. 同花顺热点
CREATE TABLE IF NOT EXISTS ths_hot_stocks (
    code        VARCHAR NOT NULL,
    trade_date  DATE NOT NULL,
    name        VARCHAR,
    close       DOUBLE,
    change_pct  DOUBLE,
    turnover    DOUBLE,
    amount      DOUBLE,
    reason      VARCHAR,
    dde_net     DOUBLE,
    market      VARCHAR,
    PRIMARY KEY (code, trade_date)
);

-- 7. 概念板块归属 (百度)
CREATE TABLE IF NOT EXISTS concept_blocks (
    code        VARCHAR NOT NULL,
    trade_date  DATE NOT NULL,
    block_type  VARCHAR,
    block_name  VARCHAR,
    change_pct  DOUBLE,
    PRIMARY KEY (code, trade_date, block_type, block_name)
);

-- 8. 个股资金流向 (百度)
CREATE TABLE IF NOT EXISTS fund_flow_daily (
    code        VARCHAR NOT NULL,
    trade_date  DATE NOT NULL,
    close       DOUBLE,
    change_pct  DOUBLE,
    main_net    DOUBLE,
    super_net   DOUBLE,
    large_net   DOUBLE,
    medium_net  DOUBLE,
    retail_net  DOUBLE,
    PRIMARY KEY (code, trade_date)
);

-- 9. 龙虎榜
CREATE TABLE IF NOT EXISTS dragon_tiger (
    code        VARCHAR NOT NULL,
    trade_date  DATE NOT NULL,
    name        VARCHAR,
    reason      VARCHAR,
    close       DOUBLE,
    change_pct  DOUBLE,
    net_buy     DOUBLE,
    buy_amt     DOUBLE,
    sell_amt    DOUBLE,
    turnover    DOUBLE,
    PRIMARY KEY (code, trade_date)
);

-- 10. 限售解禁
CREATE TABLE IF NOT EXISTS lockup_expiry (
    code        VARCHAR NOT NULL,
    expire_date DATE NOT NULL,
    share_type  VARCHAR,
    shares      DOUBLE,
    ratio       DOUBLE,
    float_ratio DOUBLE,
    PRIMARY KEY (code, expire_date)
);

-- 11. 行业对比
CREATE TABLE IF NOT EXISTS industry_daily (
    trade_date  DATE NOT NULL,
    ind_name    VARCHAR NOT NULL,
    change_pct  DOUBLE,
    turnover    DOUBLE,
    net_inflow  DOUBLE,
    up_count    INTEGER,
    down_count  INTEGER,
    leader      VARCHAR,
    PRIMARY KEY (trade_date, ind_name)
);
