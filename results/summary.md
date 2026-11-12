# Resumo dos benchmarks

As linhas agregam as repetições de cada célula pela média aritmética.

| Experimento | Operação | Algoritmo | Cenário | Repetições | Medido | Estimado | Diferença | Tempo (s) | Hit rate |
|---|---|---|---|---:|---:|---:|---:|---:|---:|
| natural_join | large_large | block_nested_loop | a | 3 | 91456.00 | 91456.00 | +0.00% | 138.747891 | 0.00% |
| natural_join | large_large | block_nested_loop | b | 3 | 358313.00 | 358313.00 | +0.00% | 99.928018 | 0.03% |
| natural_join | large_large | block_nested_loop | c | 3 | 516407.00 | 516407.00 | +0.00% | 344.550874 | 0.03% |
| natural_join | large_large | block_nested_loop | d | 3 | 358313.00 | 358313.00 | +0.00% | 115.190850 | 0.03% |
| natural_join | large_large | block_nested_loop | e | 3 | 91456.00 | 91456.00 | +0.00% | 151.495954 | 0.00% |
| natural_join | large_large | partition_hash | a | 3 | 46785.00 | 6933.00 | +574.82% | 36.848315 | 94.61% |
| natural_join | large_large | partition_hash | b | 3 | 49312.00 | 14742.00 | +234.50% | 36.550514 | 94.07% |
| natural_join | large_large | partition_hash | c | 3 | 50445.00 | 16659.00 | +202.81% | 126.335930 | 93.89% |
| natural_join | large_large | partition_hash | d | 3 | 49312.00 | 14742.00 | +234.50% | 40.818700 | 94.07% |
| natural_join | large_large | partition_hash | e | 3 | 46785.00 | 6933.00 | +574.82% | 40.944703 | 94.61% |
| natural_join | large_large | sort_merge | a | 3 | 16488.00 | 16177.00 | +1.92% | 44.915365 | 98.62% |
| natural_join | large_large | sort_merge | b | 3 | 13500.00 | 13404.00 | +0.72% | 39.010312 | 98.50% |
| natural_join | large_large | sort_merge | c | 3 | 5553.00 | 5553.00 | +0.00% | 17.947063 | 0.04% |
| natural_join | large_large | sort_merge | d | 3 | 13500.00 | 13404.00 | +0.72% | 45.188434 | 98.50% |
| natural_join | large_large | sort_merge | e | 3 | 16488.00 | 16177.00 | +1.92% | 50.628796 | 98.62% |
| natural_join | small_large | block_nested_loop | a | 3 | 897.00 | 897.00 | +0.00% | 0.821771 | 0.00% |
| natural_join | small_large | block_nested_loop | b | 3 | 899.00 | 899.00 | +0.00% | 0.874078 | 0.11% |
| natural_join | small_large | block_nested_loop | c | 3 | 4002.00 | 4002.00 | +0.00% | 1.002992 | 0.05% |
| natural_join | small_large | block_nested_loop | d | 3 | 899.00 | 899.00 | +0.00% | 0.858121 | 0.11% |
| natural_join | small_large | block_nested_loop | e | 3 | 897.00 | 897.00 | +0.00% | 0.841369 | 0.00% |
| natural_join | small_large | partition_hash | a | 3 | 4451.00 | 2691.00 | +65.40% | 3.132805 | 88.30% |
| natural_join | small_large | partition_hash | b | 3 | 4453.00 | 2697.00 | +65.11% | 3.171086 | 88.29% |
| natural_join | small_large | partition_hash | c | 3 | 5914.00 | 12006.00 | -50.74% | 3.292667 | 80.86% |
| natural_join | small_large | partition_hash | d | 3 | 4453.00 | 2697.00 | +65.11% | 3.142194 | 88.29% |
| natural_join | small_large | partition_hash | e | 3 | 4451.00 | 2691.00 | +65.40% | 3.226120 | 88.30% |
| natural_join | small_large | sort_merge | a | 3 | 6489.00 | 6275.00 | +3.41% | 6.839825 | 94.49% |
| natural_join | small_large | sort_merge | b | 3 | 6488.00 | 6275.00 | +3.39% | 6.741376 | 94.49% |
| natural_join | small_large | sort_merge | c | 3 | 4002.00 | 4002.00 | +0.00% | 0.999920 | 0.05% |
| natural_join | small_large | sort_merge | d | 3 | 6488.00 | 6275.00 | +3.39% | 6.770200 | 94.49% |
| natural_join | small_large | sort_merge | e | 3 | 6489.00 | 6275.00 | +3.41% | 6.710360 | 94.49% |
| natural_join | small_small | block_nested_loop | a | 3 | 10.00 | 10.00 | +0.00% | 0.008248 | 0.00% |
| natural_join | small_small | block_nested_loop | b | 3 | 12.00 | 12.00 | +0.00% | 0.007645 | 7.69% |
| natural_join | small_small | block_nested_loop | c | 3 | 26.00 | 26.00 | +0.00% | 0.009140 | 7.14% |
| natural_join | small_small | block_nested_loop | d | 3 | 12.00 | 12.00 | +0.00% | 0.007992 | 7.69% |
| natural_join | small_small | block_nested_loop | e | 3 | 10.00 | 10.00 | +0.00% | 0.007450 | 0.00% |
| natural_join | small_small | partition_hash | a | 3 | 108.00 | 30.00 | +260.00% | 0.047367 | 85.62% |
| natural_join | small_small | partition_hash | b | 3 | 110.00 | 36.00 | +205.56% | 0.048056 | 85.11% |
| natural_join | small_small | partition_hash | c | 3 | 124.00 | 78.00 | +58.97% | 0.049983 | 81.48% |
| natural_join | small_small | partition_hash | d | 3 | 110.00 | 36.00 | +205.56% | 0.050134 | 85.11% |
| natural_join | small_small | partition_hash | e | 3 | 108.00 | 30.00 | +260.00% | 0.048188 | 85.62% |
| natural_join | small_small | sort_merge | a | 3 | 32.00 | 30.00 | +6.67% | 0.026308 | 93.10% |
| natural_join | small_small | sort_merge | b | 3 | 31.00 | 30.00 | +3.33% | 0.026206 | 92.53% |
| natural_join | small_small | sort_merge | c | 3 | 26.00 | 26.00 | +0.00% | 0.008968 | 7.14% |
| natural_join | small_small | sort_merge | d | 3 | 31.00 | 30.00 | +3.33% | 0.026784 | 92.53% |
| natural_join | small_small | sort_merge | e | 3 | 32.00 | 30.00 | +6.67% | 0.027000 | 93.10% |
| selection | range_cr_1pct | bplus_primary | b | 3 | 37.00 | 39.00 | -5.13% | 0.016198 | 2.63% |
| selection | range_cr_1pct | bplus_secondary | c | 3 | 273.00 | 194.00 | +40.72% | 0.022639 | 1.80% |
| selection | range_cr_1pct | range_scan | a | 3 | 896.00 | 896.00 | +0.00% | 1.061912 | 0.00% |
| selection | range_cr_50pct | bplus_primary | b | 3 | 1949.00 | 1941.00 | +0.41% | 0.757832 | 0.05% |
| selection | range_cr_50pct | bplus_secondary | c | 3 | 10339.00 | 10061.00 | +2.76% | 0.890839 | 1.93% |
| selection | range_cr_50pct | range_scan | a | 3 | 896.00 | 896.00 | +0.00% | 1.053762 | 0.00% |
| selection | range_dre_1pct | bplus_primary | b | 3 | 36.00 | 38.00 | -5.26% | 0.018612 | 2.70% |
| selection | range_dre_1pct | hash_secondary_fallback_scan | c | 3 | 896.00 | 896.00 | +0.00% | 1.047967 | 0.00% |
| selection | range_dre_1pct | range_scan | a | 3 | 896.00 | 896.00 | +0.00% | 1.060456 | 0.00% |
| selection | range_dre_50pct | bplus_primary | b | 3 | 1756.00 | 1748.00 | +0.46% | 0.741873 | 0.06% |
| selection | range_dre_50pct | hash_secondary_fallback_scan | c | 3 | 896.00 | 896.00 | +0.00% | 1.046966 | 0.00% |
| selection | range_dre_50pct | range_scan | a | 3 | 896.00 | 896.00 | +0.00% | 1.052597 | 0.00% |
| selection | unique_eq_dre | bplus_primary | b | 3 | 4.00 | 3.00 | +33.33% | 0.002413 | 20.00% |
| selection | unique_eq_dre | hash_secondary | c | 3 | 2.00 | 2.00 | +0.00% | 0.001084 | 0.00% |
| selection | unique_eq_dre | linear_scan | a | 3 | 1.00 | 448.00 | -99.78% | 0.000180 | 0.00% |
