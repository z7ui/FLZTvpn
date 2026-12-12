import json
import os
import urllib.error
import urllib.request

USER_AGENT = (
    'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
    'AppleWebKit/537.36 (KHTML, like Gecko) '
    'Chrome/128.0.0.0 Safari/537.36 Edg/128.0.0.0'
)


def parse_json(raw):
    try:
        return json.loads(raw)
    except Exception:
        return {'_raw': raw[:300]}


def http(method, url, data=None, headers=None, timeout=20):
    hdr = {'User-Agent': USER_AGENT}
    body = None
    if data is not None:
        hdr['Content-Type'] = 'application/json'
        body = json.dumps(data).encode('utf-8')
    if headers:
        hdr.update(headers)
    req = urllib.request.Request(url, data=body, headers=hdr, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, parse_json(resp.read().decode('utf-8', 'replace'))
    except urllib.error.HTTPError as exc:
        return exc.code, parse_json(exc.read().decode('utf-8', 'replace'))
    except Exception as exc:
        return None, {'error': f'{type(exc).__name__}: {exc}'}


def parse_base_urls(env):
    raw = env.get('BASE_URL', '') or env.get('BASE_URLS', '') or ''
    raw = raw.replace('，', ',')
    return [u.strip().rstrip('/') for u in raw.split(',') if u.strip()]


def mb(num):
    try:
        return round(int(num) / 1024 / 1024, 2)
    except Exception:
        return 0


def sign_in(base, email, password):
    status, data = http(
        'POST',
        base + '/api/auth/sign-in/email',
        {'email': email, 'password': password},
    )
    token = data.get('token') if isinstance(data, dict) else None
    if status != 200 or not token:
        print(f'登录失败 {base}: HTTP {status} {str(data)[:200]}')
        return None
    return token


def get_access_token(base, refresh_token):
    status, data = http(
        'GET',
        base + '/api/auth/token',
        headers={'Authorization': 'Bearer ' + refresh_token},
    )
    token = data.get('token') if isinstance(data, dict) else None
    if status != 200 or not token:
        print(f'获取访问令牌失败 {base}: HTTP {status} {str(data)[:200]}')
        return None
    return token


def rpc(base, access_token, path):
    status, data = http(
        'POST',
        base + '/api/rpc/client/' + path,
        {},
        {'Authorization': 'Bearer ' + access_token},
    )
    payload = data.get('json', data) if isinstance(data, dict) else data
    return status == 200, payload, status


def pool_state(base, access_token):
    ok, payload, status = rpc(base, access_token, 'trafficPool/get')
    if not ok:
        print(f'读取流量池失败 {base}: HTTP {status} {str(payload)[:200]}')
        return None
    return payload


def run_on_base(base, email, password):
    print(f'尝试站点：{base}')
    refresh_token = sign_in(base, email, password)
    if not refresh_token:
        return False
    access_token = get_access_token(base, refresh_token)
    if not access_token:
        return False

    before = pool_state(base, access_token)
    if before is None:
        return False

    claimable = int(before.get('claimableBytes', 0) or 0)
    balance = int(before.get('balanceBytes', 0) or 0)
    print(f'当前可领：{mb(claimable)}MB，余额：{mb(balance)}MB，下次：{before.get("claimAvailableAt")}')

    if claimable <= 0:
        print('今天已签到或暂无可领流量，无需重复签到。')
        return True

    ok, payload, status = rpc(base, access_token, 'trafficPool/checkIn')
    if not ok:
        code = payload.get('code') if isinstance(payload, dict) else None
        if code == 'CHECK_IN_UNAVAILABLE':
            again = pool_state(base, access_token)
            if again is not None and int(again.get('claimableBytes', 0) or 0) <= 0:
                print('签到窗口刚关闭，复查显示已领取，判定为已完成。')
                return True
        print(f'签到请求失败 {base}: HTTP {status} {str(payload)[:200]}')
        return False

    after = pool_state(base, access_token)
    if after is None:
        print('签到后复查失败，无法确认是否到账。')
        return False
    after_claimable = int(after.get('claimableBytes', 0) or 0)
    after_balance = int(after.get('balanceBytes', 0) or 0)
    if after_claimable > 0:
        print(f'签到后仍有 {mb(after_claimable)}MB 可领，判定失败。')
        return False
    if after_balance < balance:
        print('签到后余额没有增加，判定失败。')
        return False
    print(f'签到成功并已复查：余额 {mb(after_balance)}MB，本次到账 {mb(after_balance - balance)}MB。')
    return True


def main():
    env = dict(os.environ)
    bases = parse_base_urls(env)
    email = env.get('EMAIL')
    password = env.get('PASSWORD')
    if not bases:
        raise SystemExit('BASE_URL 未配置')
    if not email or not password:
        raise SystemExit('EMAIL 或 PASSWORD 未配置')

    for base in bases:
        if run_on_base(base, email, password):
            return
    raise SystemExit('所有域名签到失败，任务未完成')


if __name__ == '__main__':
    main()
