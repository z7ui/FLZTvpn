import os
import requests
from dotenv import load_dotenv

headers = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36 Edg/128.0.0.0'
}


def load_env():
    load_dotenv()
    return dict(os.environ)


def parse_base_urls(env):
    raw = env.get('BASE_URL', '') or env.get('BASE_URLS', '') or ''
    raw = raw.replace('，', ',')
    return [u.strip().rstrip('/') for u in raw.split(',') if u.strip()]


def auth_headers(token):
    h = dict(headers)
    h['Access-Token'] = token
    return h


def login(base, email, password):
    url = base + '/api/token'
    try:
        response = requests.post(
            url=url,
            data={'email': email, 'passwd': password},
            headers=headers,
            timeout=15,
        )
    except requests.RequestException as exc:
        print(f'登录请求失败 {base}: {exc}')
        return None
    if response.status_code != 200:
        print(f'登录失败 {base}: HTTP {response.status_code}')
        return None
    try:
        token = response.json()['token']
    except Exception:
        print(f'登录解析失败 {base}: {response.text[:200]}')
        return None
    if not token:
        print(f'登录失败 {base}: 响应里没有 token')
        return None
    return token


def checkin(base, token):
    url = base + '/api/user/checkin'
    try:
        response = requests.get(url=url, headers=auth_headers(token), timeout=15)
        print(f'签到结果 {base}: {response.json()["result"]}')
        return True
    except Exception as exc:
        print(f'签到失败 {base}: {exc}')
        return False


def get_user_info(base, token):
    url = base + '/api/user/info'
    try:
        response = requests.get(url=url, headers=auth_headers(token), timeout=15)
        return response.json()['result']['data']
    except Exception as exc:
        print(f'获取用户信息失败 {base}: {exc}')
        return None


def convert_traffic(base, token, traffic):
    url = base + '/api/user/koukanntraffic'
    try:
        response = requests.get(
            url=url,
            headers=auth_headers(token),
            params={'traffic': str(traffic)},
            timeout=15,
        )
        print(f'流量转换结果 {base}: {response.json()["msg"]}')
        return True
    except Exception as exc:
        print(f'流量转换失败 {base}: {exc}')
        return False


def main():
    env = load_env()
    bases = parse_base_urls(env)
    email = env.get('EMAIL')
    password = env.get('PASSWORD')
    if not bases:
        raise SystemExit('BASE_URL 未配置')
    if not email or not password:
        raise SystemExit('EMAIL 或 PASSWORD 未配置')

    token = None
    used_base = None
    for base in bases:
        print(f'尝试登录：{base}')
        candidate = login(base, email, password)
        if candidate:
            token = candidate
            used_base = base
            print(f'登录成功：{base}')
            break
    if not token:
        raise SystemExit('所有域名登录失败，签到未完成')

    if not checkin(used_base, token):
        raise SystemExit('签到请求失败')

    data = get_user_info(used_base, token)
    if data is None:
        raise SystemExit('获取用户信息失败')

    try:
        traffic = int(int(data['transfer_checkin']) / 1024 / 1024)
    except Exception as exc:
        print(f'解析待转换流量失败: {exc}')
        raise SystemExit('解析待转换流量失败')
    print(f'签到获得的剩余流量: {traffic}MB')

    if traffic > 0:
        if not convert_traffic(used_base, token, traffic):
            raise SystemExit('流量转换失败')
    else:
        print('没有需要转换的流量，明天再来吧！')


if __name__ == '__main__':
    main()
