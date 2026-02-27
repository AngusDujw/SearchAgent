# Scholar 方向/专题聚类配置（无监督）

先对所有检索到的论文（title + abstract）做**无监督聚类**，再按簇统计；方向由数据自动形成。

```yaml
clustering:
  max_clusters: 10
  llm_model: gemini-2.5-flash
```
