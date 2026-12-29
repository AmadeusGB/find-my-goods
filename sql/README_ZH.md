# 数据库配置和升级

[English](README.md)

Compose 会用 [pgvector](https://github.com/pgvector/pgvector) 和 `init.sql` 初始化新的 PostgreSQL 16 数据库。连接地址默认为 `postgresql://find_my_goods:find_my_goods@127.0.0.1:8941/find_my_goods`，对应 `docker-compose.yml` 里公开的本机开发配置。

也可以用单独的 PostgreSQL 16 实例。让实例能安装 pgvector，并把 PostgreSQL 连接地址设为 `DATABASE_URL`。新库使用能建扩展和表的角色运行脚本。升级时，先停旧应用，用原来的表所有者对已装 pgvector 的库运行同一脚本。先装好 `psql`，在终端里设好 `DATABASE_URL`，再从项目根目录运行；写在 `.env` 里的地址，这条命令读不到。

```sh
psql -X -v ON_ERROR_STOP=1 "$DATABASE_URL" -f sql/init.sql
```

脚本可以重复执行。新库用一张表。2024 年旧库会保留已有数据，并增加一个接收其他日期的分区。查询改为按向量距离精确排序，脚本会移除旧的近似索引。旧版入库时覆盖掉的拍照时间无法从数据库恢复。旧库里仍待处理的照片可用原图和原拍照时间重新上传。

数据库保存照片的路径、拍摄信息和向量。运行时请保留原工作目录和本地照片；备份时请同时备份数据库和照片目录。
