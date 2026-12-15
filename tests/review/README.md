# 代码评审回归

本目录对应 2026-12-14 的代码问题，补充缺陷回归，不替代七模块验收及原生 PostgreSQL 回归。

| 评审项 | 回归测试 |
| --- | --- |
| 1. Oracle Schema | 编译保留 Schema、同名表 CRUD 隔离、原 KB-SA-017 跨 Schema 反射 |
| 2. 多结果集 | 拒绝异构结果及空结果集合并；KB-EXEC-028、030、031、033、049、052、056、057 验证限制及恢复 |
| 3. 参数方向计数 | MySQL # 注释/反引号、Oracle q 引号、SQL Server 方括号中的伪占位符 |
| 4. 语句缓存回收 | 转换 SQL 相同但对象不同，旧对象进入关闭队列 |
| 5. Oracle 表达式 | 字符串、标识符、q 引号及带模式类型名中的 :: 不破坏原定义 |
| 6. Decimal | 三模式 NUMERIC(18,2)、(20,4)、(20,18)、(38,18) 插入、更新、批量和原生/ORM 双向读写，检查 Decimal 类型及反射精度 |
| 7. 重复转换 | MySQL 普通/零值/负数/超过 24 小时/微秒 TIME；SQL Server BIT、UUID 双向绑定与类型核对 |
| 8. DEALLOCATE | 尾注释、前注释、关键字间注释及引号内 ALL |
| 9. 架构及超时 | Engine 类不变、异模式连接被关闭、Connection/PreparedStatement 保存点创建计入超时、发送保存点后响应中断仍尝试回滚、BEGIN 已执行时的超时恢复；KB-EXEC-034 验证事务恢复 |

评审场景同时覆盖三模式过程内首个、中间、末尾、全部空结果集及不同列数/类型；
行接口明确拒绝多结果集后连接仍可查询。另验证错误连接子类的客户端和服务端清理、
服务端拒绝 BEGIN 后状态恢复，以及批量执行、收尾和恢复阶段超时/取消。
2026-12-15 实际执行 75 项通过，原始记录位于
`docs/_static/kes-testing/review-20261215/overall-check.xml`。

```bash
python -m pytest tests/review -m unit -q
ASYNCKB_KES_PASSWORD='<测试密码>' python -m pytest tests/review -q
```

实库默认连接三个本地 KES test 数据库，使用与 `tests/kes` 相同的连接环境变量。执行集成回归前设置 `ASYNCKB_KES_PASSWORD`，并按需设置各模式端口、用户和数据库。
