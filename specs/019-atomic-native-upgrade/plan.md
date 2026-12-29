1. 保留历史迁移逻辑，将新增 DDL/版本锁定到 BEGIN IMMEDIATE … COMMIT，异常 rollback 和关闭连接。
2. 测试 v11/v12/v13 故障注入后 schema、所有行、设置文件逐项相同，解除故障后重试、重启幂等、integrity_check 正常。
3. 在隔离 Windows 工作目录，用正式 v0.4.0 下载 ZIP（核对官方 SHA256）及新便携 ZIP 同一临时数据目录测试，独立备份/恢复；重新打包候选及编译安装器，记录校验。未执行真实用户安装/卸载升级。
