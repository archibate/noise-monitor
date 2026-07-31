# noise-monitor

内置麦克风噪音监控。后台每秒记一次 A 计权声级到 SQLite，终端里看实时波形，SSH 上查历史。

## 安装

```bash
./install.sh
```

装 `noise` 到 `~/.local/bin/`，同时把采集器注册成 systemd user service 并开机自启。

## 用法

| 命令 | 作用 |
| --- | --- |
| `noise` | 实时 TUI，大字号当前分贝 + 最近 N 分钟波形 |
| `noise now` | 打印当前分贝，一行，适合脚本（`--plain` 只出数字） |
| `noise history` | 最近 24 小时 min/max/avg + 波形 + 最吵/最静时段 |
| `noise query "7/30 8:00-12:00"` | 指定时段统计 + ASCII 波形 |
| `noise peak` | 今日峰值 top 10 |
| `noise daemon` | 前台跑采集器，systemd 用 |

TUI 里 `+` / `-` 切换时间窗口（1/5/10/30/60/180 分钟），`q` 退出。

`query` 的时段写法：`7/30 8:00-12:00`、`2026-07-30 8:00-12:00`、`today 9-18`、`yesterday`、`7/30`、`20:00-2:00`（跨零点）。

## 服务管理

```bash
systemctl --user status noise-monitor
systemctl --user restart noise-monitor
journalctl --user -u noise-monitor -f
```

## 配置

全部走环境变量，改完重启服务生效：

| 变量 | 默认 | 说明 |
| --- | --- | --- |
| `NOISE_DB_OFFSET` | `42.6` | dBFS → dB(A) 的标定偏移 |
| `NOISE_DEVICE` | PipeWire 默认输入 | 换成别的采集设备 |
| `NOISE_PULSE_SOURCE` | `@DEFAULT_SOURCE@` | 从哪个源读采集音量做补偿 |
| `NOISE_DB_PATH` | `data/noise.db` | 数据库位置 |
| `NOISE_RETENTION_DAYS` | `30` | 超期数据自动清理，`0` 表示永久保留 |
| `NOISE_STALE_SECONDS` | `10` | 数据多久没更新就判定采集器掉线 |
| `NOISE_SAMPLE_RATE` | `48000` | 采样率 |

## 音量补偿

PipeWire 的采集音量是一比一缩放采样值的：滑块从 35% 推到 70%，PipeWire 报告增益 +18.07 dB，采集到的电平实测跟着涨 18.1 dB。所以采集器每秒读一次当前音量（一次 `pactl` 调用约 7 毫秒），记录时把这份增益减掉 —— 量的是房间，不是滑块，调音量不再让历史数据断层。

三个边界：音量推得太高会削顶，削掉的部分补偿不回来；滑块正好在某一秒中间动了，那一秒没有单一增益可用，直接跳过；把麦克风静音后采到的是纯数字零，这段同样留空，而不是记一串假的低值。

## 关于绝对数值

麦克风没有用声级计标定过，存进库的是补偿后的 `dBFS(A)` 加一个固定偏移量，所以**相对变化可信、绝对值只能算估计**。安静房间大约落在 25~40 `dB(A)`。要更准就拿手机分贝计在几个不同响度下对一下，改 `NOISE_DB_OFFSET` 即可 —— 注意改了不会重算历史数据。

采集走 PipeWire 默认输入源，插上 USB 耳机后录的就是耳机麦，需要固定内置麦克风就设 `NOISE_DEVICE`。
