#!/bin/bash

echo "=== Getting Elasticsearch Index Mapping ==="
curl -X GET "localhost:9200/products/_mapping?pretty"

echo -e "\n\n=== Getting Sample Product with Variations ==="
curl -X GET "localhost:9200/products/_search?pretty" -H 'Content-Type: application/json' -d'
{
  "size": 1,
  "query": {
    "nested": {
      "path": "variations",
      "query": {
        "exists": {
          "field": "variations"
        }
      }
    }
  }
}'

echo -e "\n\n=== Getting All Variation Attributes ==="
curl -X GET "localhost:9200/products/_search?pretty" -H 'Content-Type: application/json' -d'
{
  "size": 0,
  "aggs": {
    "variations": {
      "nested": {
        "path": "variations"
      },
      "aggs": {
        "attribute_keys": {
          "terms": {
            "field": "variations.attributes",
            "size": 100
          }
        }
      }
    }
  }
}'