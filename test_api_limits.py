"""测试 NewAPI 的最大输入和输出 tokens"""
import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

import requests
import json

API_KEY = "sk-GMSh9Xk4L3rq7gzhjPfeowXnM7X338LlDK92BQHHzzEyyGXv"
BASE_URL = "http://meihukeji.com:3001/v1/messages"
MODEL = "claude-sonnet-4-5-20250929"

def test_max_input_tokens():
    """测试最大输入 tokens"""
    print("=" * 60)
    print("测试最大输入 tokens")
    print("=" * 60)

    # 生成不同长度的输入文本
    test_sizes = [50000, 100000, 150000, 180000, 200000]

    for size in test_sizes:
        text = "A" * size  # 英文字符，约1字符=1token

        payload = {
            "model": MODEL,
            "max_tokens": 10,
            "messages": [
                {"role": "user", "content": f"{text}\n\nReply 'OK'"}
            ]
        }

        headers = {
            "x-api-key": API_KEY,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json"
        }

        print(f"\n测试输入大小: ~{size} tokens")
        try:
            response = requests.post(BASE_URL, json=payload, headers=headers, timeout=120)

            if response.status_code == 200:
                result = response.json()
                usage = result.get('usage', {})
                input_tokens = usage.get('input_tokens', 0)
                print(f"✓ 成功 - 实际输入 tokens: {input_tokens}")
                print(f"  完整响应: {json.dumps(usage, ensure_ascii=False)}")
            else:
                print(f"✗ 失败 - 状态码: {response.status_code}")
                error_data = response.json() if response.headers.get('content-type', '').startswith('application/json') else response.text
                print(f"  错误: {error_data}")
                if response.status_code >= 400:
                    print(f"  → 可能达到输入限制: ~{size} tokens")
                    break
        except requests.exceptions.Timeout:
            print(f"✗ 超时 - 可能达到输入限制: ~{size} tokens")
            break
        except Exception as e:
            print(f"✗ 异常: {str(e)}")
            break

def test_max_output_tokens():
    """测试最大输出 tokens"""
    print("\n" + "=" * 60)
    print("测试最大输出 tokens")
    print("=" * 60)

    # 测试不同的 max_tokens 值，要求模型输出到达限制
    test_sizes = [4000, 8000, 16000, 32000, 64000, 100000]

    for max_tokens in test_sizes:
        payload = {
            "model": MODEL,
            "max_tokens": max_tokens,
            "messages": [
                {"role": "user", "content": "Please write a very long story. Keep writing until you reach the token limit. Start counting from 1 and continue: 1, 2, 3, 4, 5..."}
            ]
        }

        headers = {
            "x-api-key": API_KEY,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json"
        }

        print(f"\n测试 max_tokens: {max_tokens}")
        try:
            response = requests.post(BASE_URL, json=payload, headers=headers, timeout=180)

            if response.status_code == 200:
                result = response.json()
                usage = result.get('usage', {})
                output_tokens = usage.get('output_tokens', 0)
                stop_reason = result.get('stop_reason', 'unknown')
                print(f"✓ 成功 - 实际输出: {output_tokens} tokens, 停止原因: {stop_reason}")

                if stop_reason == "max_tokens":
                    print(f"  → 达到 max_tokens 限制")
                elif stop_reason == "end_turn":
                    print(f"  → 模型自然结束（未达到限制）")
            else:
                print(f"✗ 失败 - 状态码: {response.status_code}")
                error_data = response.json() if response.headers.get('content-type', '').startswith('application/json') else response.text
                print(f"  错误: {error_data}")
                if response.status_code >= 400:
                    print(f"  → 可能达到输出限制: {max_tokens} tokens")
                    break
        except Exception as e:
            print(f"✗ 异常: {str(e)}")
            break

if __name__ == "__main__":
    print(f"API 端点: {BASE_URL}")
    print(f"模型: {MODEL}\n")

    # 测试输入限制
    test_max_input_tokens()

    # 测试输出限制
    test_max_output_tokens()

    print("\n" + "=" * 60)
    print("测试完成")
    print("=" * 60)
