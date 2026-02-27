# Scholar 方向/专题聚类配置（无监督）

先对所有检索到的论文（title + abstract）做**无监督聚类**，再按簇统计；方向由数据自动形成，不预设学科标签。  
复制为 `scholar_clusters.md` 后可按需调整下面参数。

## 说明

- **流程**：先用大语言模型的文本向量（embeddings）表示每篇论文的 title+abstract，再在向量空间里做 KMeans 聚类；每个簇用代表性论文标题自动命名。
- **适用**：任意学科；簇数与命名均来自数据与下述参数，无需手写类别列表。

## 聚类参数（YAML）

```yaml
clustering:
  # 建议的最大簇数（Gemini 会参考，但不保证严格等于）
  max_clusters: 10
  # 使用的对话模型
  llm_model: gemini-2.5-flash
```
