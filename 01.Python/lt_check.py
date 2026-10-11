#! /usr/bin/python3
# _*_ coding:UTF-8 _*_

import json
import os
import re
import smtplib
import sys
import time
from email.header import Header
from email.mime.text import MIMEText
from email.utils import formataddr
from datetime import datetime, timedelta
from bs4 import BeautifulSoup

import requests

# avoid ssl error
# requests.packages.urllib3.util.ssl_1.DEFAU1LT_CIPHERS = 'ALL:@SECLEVEL=1'
requests.packages.urllib3.util.ssl_.DEFAULT_CIPHERS = "TLS13-CHACHA20-POLY1305-SHA256:TLS13-AES-128-GCM-SHA256:TLS13-AES-256-GCM-SHA384:ECDHE:!COMPLEMENTOFDEFAULT"

usr_input_code = ""
list_prize_level = []
report_file_name = 'exec_result.html'
end_period_num = 99999
proxies = {
    'http': 'http://127.0.0.1:10809',
    'https': 'http://127.0.0.1:10809'
}

using_proxy = False
request_timeout = 15


class LotteryDataUnavailable(Exception):
    pass


def lottery_code_check(input_code, release_code):
    """
    check code
    :param input_code: the code you buy
    :param release_code: the code publish by office
    :return: the prize
    """
    # print(f"input_code={input_code} release_code={release_code}")
    input_code = input_code.strip()
    release_code = release_code.strip()

    if input_code.find("+") < 0:
        return [0, -998]
    if release_code.find("+") < 0:
        return [0, -999]

    regex = re.compile("\\s")
    input_code = regex.sub('', input_code)
    release_code = regex.sub('', release_code)
    if input_code == release_code:
        return [1, 9999]
    end = input_code.index("+")
    index = 0
    front_hit = 0
    tail_hit = 0
    # print(f"input len({len(input_code)}) release len({len(release_code)})")
    while index + 1 < end:
        if input_code[index] == release_code[index] and input_code[index + 1] == release_code[index + 1]:
            front_hit = front_hit + 1
        index += 2
    index = end + 1
    while index + 1 < len(input_code):
        if input_code[index] == release_code[index] and input_code[index + 1] == release_code[index + 1]:
            tail_hit = tail_hit + 1
        index += 2
    if front_hit == 5 and tail_hit == 1:
        return [2, 999]
    if front_hit == 5:
        return [3, 10000]
    if front_hit == 4 and tail_hit == 2:
        return [4, 3000]
    if front_hit == 4 and tail_hit == 1:
        return [5, 300]
    if front_hit == 3 and tail_hit == 2:
        return [6, 200]
    if front_hit == 4:
        return [7, 100]
    if (front_hit == 3 and tail_hit == 1) or (front_hit == 2 and tail_hit == 2):
        return [8, 15]
    if (front_hit == 3) or (front_hit == 2 and tail_hit == 1) or (front_hit == 1 and tail_hit == 2) or (tail_hit == 2):
        return [9, 5]
    return [0, 0]


def get_lottery_info_from_office(end_period_num) -> bool:
    lt_list = get_last_release_num()
    current_date = lt_list[0][0]
    current_period_num = lt_list[0][1]
    origin_code = lt_list[0][2]

    ret_list = lottery_code_check(usr_input_code, origin_code)
    global list_prize_level
    list_prize_level = ret_list
    if ret_list[0] != 0:
        regex = re.compile("\\s")
        tp_input_code = regex.sub('', usr_input_code)
        tp_release_code = regex.sub('', origin_code)
        tp_str = f"\nCongratulate you are so lucky {ret_list}input_code-->release_code:" \
                 f"{tp_input_code}{tp_release_code}\n"
        write_exec_result_to_file(tp_str)
    else:
        tp_str = f"nothing hit..."
        write_exec_result_to_file(tp_str)
    success_msg = f"\nthe cur period num:{current_period_num} date:{current_date}\nthe end period num:{end_period_num}" \
                  f"\nusr_input_code:{usr_input_code}\noffice_rea_code:{origin_code}"
    # write_exec_result_to_file(success_msg)
    # print office release code
    lt_index = 0
    while lt_index < len(lt_list) and lt_index < 4:
        office_release_origin_code = lt_list[lt_index][2]
        # print(f"office release code:{office_release_origin_code}")
        success_msg = success_msg + f"\noffice release code:{office_release_origin_code}"
        print(
            f"\noffice release code:发售日期:{lt_list[lt_index][0]} 期号:{lt_list[lt_index][1]} 发布:{lt_list[lt_index][2]}")
        lt_index = lt_index + 1
    write_exec_result_to_file(success_msg)
    if (end_period_num - 2) <= int(current_period_num) < (end_period_num + 2):
        # avoid too much email send to user if beyond date to much
        return True
    else:
        return False


def get_last_release_num() -> list:
    """
    获取最新的公布的信息
    尝试多个渠道只返回一组有效的list，一条list包含多组元组数据(日期，期号，号码)
    :return:
    """
    sources = (
        ('gdtc', get_last_info_from_gdtc),
        ('gstc', get_last_info_from_gstc),
        ('gdtc2', get_last_info_from_gdtc2),
        ('zhcw', get_last_info_from_zhcw),
        ('sporttery', get_last_info_from_sporttery),
        ('shanghai', get_last_info_from_shanghai),
        ('jiangsu', get_last_info_from_jiangsu),
        ('lecai', get_last_info_from_lecai),
    )
    errors = []
    for name, getter in sources:
        try:
            result = getter()
            if not isinstance(result, list) or not result:
                raise ValueError('未返回开奖数据')
            date, period, code = result[0]
            int(period)
            if not date or not re.fullmatch(r'(\d{2}){5}\+(\d{2}){2}', re.sub(r'\s+', '', code)):
                raise ValueError('开奖号码格式不正确')
            print(f'{name}:{result}')
            return result
        except Exception as e:
            error = f'{name}获取数据出错: {e}'
            print(error)
            errors.append(error)

    write_exec_result_to_file('\n所有开奖数据源均获取失败：\n' + '\n'.join(errors) + '\n')
    raise LotteryDataUnavailable('所有开奖数据源均获取失败')


def get_last_info_from_gdtc() -> list:
    url = "https://www.gdlottery.cn/gdata/idx/tcnotice"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                      "Chrome/98.0.4758.102 Safari/537.36",
        "DNT": "1",
        "X-Requested-With": "XMLHttpRequest",
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": "Windows",
        "Sec-Fetch-Site": "same-origin",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Dest": "empty",
        "Referer": "https://www.gdlottery.cn/?v=1652849733245"
    }
    if using_proxy:
        r = requests.get(url, headers=headers, proxies=proxies, timeout=request_timeout)
    else:
        r = requests.get(url, headers=headers, timeout=request_timeout)
    # print(r.text)
    lt_list = json.loads(r.text)
    origin_code = lt_list[0]["kjhm"]
    current_period_num = int(lt_list[0]['drawid'])
    current_date = lt_list[0]['saleDate']

    # print(f"office_release_code={origin_code}")
    origin_code = origin_code.replace(" ", "@")
    origin_code = origin_code.replace("+", " ")
    origin_code = origin_code.replace("@", "+")
    lt_list = [(current_date, current_period_num, origin_code)]
    return lt_list
    pass


def get_last_info_from_gdtc2() -> list:
    url = "https://www.gdlottery.cn/f_html/kjgg/tcnotice.json?"
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                      "Chrome/98.0.4758.102 Safari/537.36",
        "DNT": "1",
        "X-Requested-With": "XMLHttpRequest",
        "sec-ch-ua-mobile": "?0",
        "sec-ch-ua-platform": "Windows",
        "Sec-Fetch-Site": "same-origin",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Dest": "empty",
        "Referer": "https://www.gdlottery.cn/html/help/lskj.html"
    }
    timestamp_ms = int(time.time() * 1000)
    url = url + str(timestamp_ms)
    r = requests.get(url, headers=headers, timeout=request_timeout)
    # if using_proxy:
    #     r = requests.get(url, headers=headers, proxies=proxies)
    # else:
    #     r = requests.get(url, headers=headers)
    print(r.status_code)
    # # print(r.content)
    # print(r.text)
    lt_list = json.loads(r.text)
    origin_code = lt_list[0]["kjhm"]
    current_period_num = int(lt_list[0]['drawid'])
    current_date = lt_list[0]['saleDate']
    #
    print(f"office_release_code={origin_code}")
    origin_code = origin_code.replace(" ", "@")
    origin_code = origin_code.replace("+", " ")
    origin_code = origin_code.replace("@", "+")
    lt_list = [(current_date, current_period_num, origin_code)]
    return lt_list
    pass


def get_last_info_from_gstc() -> list:
    url = 'https://www.gstc.org.cn/super_lotto/historical_record'
    gstc_list = None
    http_header = {
        "Host": "www.gstc.org.cn",
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:98.0) Gecko/20100101 Firefox/98.0",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.5",
        "Accept-Encoding": "gzip, deflate, br",
        "Connection": "keep-alive"
    }
    if using_proxy:
        response = requests.get(url, headers=http_header, proxies=proxies, timeout=request_timeout)
    else:
        response = requests.get(url, headers=http_header, timeout=request_timeout)
    # print(response.text)
    soup = BeautifulSoup(response.text, 'html.parser')
    element = soup.select('.content-box > ul > li')
    for i in range(0, len(element) - 3):
        element_content = element[i].text
        release_date = element_content[:10]
        release_code = element_content[11:16]
        release_num = element_content[17:]
        release_num = release_num[:2] + ' ' + release_num[2:4] + ' ' \
                      + release_num[4:6] + ' ' + release_num[6:8] + ' ' \
                      + release_num[8:10] + '+' + release_num[10:12] + ' ' + release_num[12:14]
        # print(f'{release_date}\t{release_code}\t{release_num}')
        gstc_list = [(release_date, int(release_code), release_num)]
        break
        pass
    return gstc_list


def get_last_info_from_zhcw() -> list:
    url = 'https://jc.zhcw.com/port/client_json.php'
    params = {
        'transactionType': '10001001',
        'lotteryId': '281',
        'issueCount': '1',
        'startIssue': '',
        'endIssue': '',
        'startDate': '',
        'endDate': '',
        'type': '0',
        'pageNum': '1',
        'pageSize': '30',
    }
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                      'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36',
        'Referer': 'https://www.zhcw.com/',
    }
    response = requests.get(url, params=params, headers=headers, timeout=request_timeout)
    response.raise_for_status()
    result = response.json()
    if result.get('resCode') != '000000' or not result.get('data'):
        raise ValueError(f"中彩网返回错误: {result.get('message', '无开奖数据')}")
    latest = result['data'][0]
    code = f"{latest['frontWinningNum']}+{latest['backWinningNum']}"
    return [(latest['openTime'], int(latest['issue']), code)]


def get_last_info_from_sporttery() -> list:
    url = 'https://webapi.sporttery.cn/gateway/lottery/getHistoryPageListV1.qry'
    params = {
        'gameNo': '85',
        'provinceId': '0',
        'pageSize': '5',
        'isVerify': '1',
        'pageNo': '1',
    }
    headers = {'User-Agent': 'curl/8.5.0'}
    response = requests.get(url, params=params, headers=headers, timeout=request_timeout)
    response.raise_for_status()
    result = response.json()
    if not result.get('success') or not result.get('value', {}).get('list'):
        raise ValueError(f"中国体彩网返回错误: {result.get('errorMessage', '无开奖数据')}")
    latest = result['value']['list'][0]
    if str(latest.get('lotteryGameNum')) != '85':
        raise ValueError('中国体彩网返回的不是大乐透数据')
    numbers = latest['lotteryDrawResult'].split()
    if len(numbers) != 7:
        raise ValueError('中国体彩网开奖号码格式不正确')
    code = ' '.join(numbers[:5]) + '+' + ' '.join(numbers[5:])
    return [(latest['lotteryDrawTime'], int(latest['lotteryDrawNum']), code)]


def get_shanghai_json(path):
    url = 'https://www.shsportslottery.com' + path
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
                      'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/148.0.0.0 Safari/537.36',
    }
    response = requests.get(url, headers=headers, timeout=request_timeout)
    response.raise_for_status()
    result = response.json()
    if result.get('ret') is not True:
        raise ValueError(f"上海体彩网返回错误: {result.get('msg', '无开奖数据')}")
    return result['data']


def parse_shanghai_record(record):
    bonus_code = record['bonusCode']
    if not re.fullmatch(r'(\d{2},){4}\d{2}#\d{2},\d{2}', bonus_code):
        raise ValueError('上海体彩网开奖号码格式不正确')
    return (record['bonusDate'], int(record['issueNo']),
            bonus_code.replace(',', ' ').replace('#', '+'))


def get_last_info_from_shanghai() -> list:
    try:
        data = get_shanghai_json('/cpsj/zxkj.json')
        latest = next(row for row in data['list'] if row.get('lotId') == 'dlt')
        return [parse_shanghai_record(latest)]
    except Exception as latest_error:
        try:
            data = get_shanghai_json('/cpsj/dlt/kjqh.json')
            issue = str(data['list'][0])
            if not re.fullmatch(r'\d{5}', issue):
                raise ValueError('上海体彩网期号格式不正确')
            detail = get_shanghai_json(f'/cpsj/dlt/kj_{issue}.json')
            if str(detail.get('issueNo')) != issue or detail.get('lotId') != 'dlt':
                raise ValueError('上海体彩网开奖详情与期号不一致')
            return [parse_shanghai_record(detail)]
        except Exception as detail_error:
            raise ValueError(f'最新开奖接口: {latest_error}; 期号详情接口: {detail_error}') from detail_error


def get_last_info_from_jiangsu() -> list:
    url = 'https://www.js-lottery.com/wfzq/dlt/data'
    response = requests.get(url, timeout=request_timeout)
    response.raise_for_status()
    page = response.text
    if 'id="_ListData"' not in page:
        raise ValueError('江苏体彩网未返回开奖列表')
    listing = page.split('id="_ListData"', 1)[1]
    for row in re.findall(r'<tr[^>]*>(.*?)</tr>', listing, re.S | re.I):
        cells = [re.sub(r'<[^>]+>', '', cell).strip()
                 for cell in re.findall(r'<td[^>]*>(.*?)</td>', row, re.S | re.I)]
        if len(cells) < 3 or not re.fullmatch(r'\d{4}-\d{2}-\d{2}', cells[0]):
            continue
        if not re.fullmatch(r'\d{5}', cells[1]):
            raise ValueError('江苏体彩网期号格式不正确')
        numbers = cells[2].split()
        if len(numbers) != 7 or any(not re.fullmatch(r'\d{2}', number) for number in numbers):
            raise ValueError('江苏体彩网开奖号码格式不正确')
        code = ' '.join(numbers[:5]) + '+' + ' '.join(numbers[5:])
        return [(cells[0], int(cells[1]), code)]
    raise ValueError('江苏体彩网未找到有效开奖数据')


def get_last_info_from_lecai() -> list:
    url = 'https://www.17500.cn/kj/list-dlt.html'
    response = requests.get(url, timeout=request_timeout)
    response.raise_for_status()
    page = response.text
    issue_match = re.search(
        r'<select[^>]*name="issue"[^>]*>\s*<option value="(20\d{5})">'
        r'第\d+期\s+(\d{4}-\d{2}-\d{2})', page, re.S | re.I)
    code_match = re.search(r'data-name="winnum"[^>]*data-v="([^"]+)"', page, re.S | re.I)
    if not issue_match or not code_match:
        raise ValueError('乐彩网未返回期号或开奖号码')
    full_issue, date = issue_match.groups()
    if full_issue[:4] != date[:4]:
        raise ValueError('乐彩网期号与开奖日期不一致')
    code = code_match.group(1).strip()
    return [(date, int(full_issue[-5:]), code)]


def write_exec_result_to_file(log_str):
    with open(report_file_name, mode="a+", encoding="UTF-8") as file:
        input_str = f"{log_str}"
        file.write(input_str)


def write_message_header():
    m_time_stamp = time.strftime("%Y_%m_%d_%H_%M_%S", time.localtime())
    tp_str = f"\n===================================\n" \
             f"the python exec at {m_time_stamp}" \
             f"\n===================================\n"
    write_exec_result_to_file(tp_str)


def send_email_with_smtp(is_out_dated, data_fetch_failed=False):
    print(f"send_email_with_smtp is_out_dated={is_out_dated} list_prize_level={list_prize_level}")
    if not data_fetch_failed and not is_out_dated and list_prize_level[0] == 0:
        print("GitHub Action Python Script, Do not trigger Send Email Action")
        return

    # print(os.environ)
    email_config_server_domain = os.environ['EMAIL_SMTP_DOMAIN']
    # print(f"1:{email_config_server_domain}")
    email_config_server_port = os.environ['EMAIL_SMTP_PORT']
    # print(f'2{email_config_server_port}')
    email_config_server_user_name = os.environ['EMAIL_SMTP_USER_NAME']
    # print(f'3{email_config_server_user_name}')
    email_config_server_user_pwd = os.environ['EMAIL_SMTP_USER_PWD']
    # print(f'4{email_config_server_user_pwd}')
    email_config_server_recv_user_name = os.environ['EMAIL_SMTP_REV']
    # print(f'5{email_config_server_recv_user_name}')

    with open(report_file_name, 'r') as report_f:
        report_string = report_f.read()
    msg = MIMEText(report_string, 'plain', 'UTF-8')
    msg['From'] = formataddr((Header("小秘书", "UTF-8").encode(), "YouKnowNothing@qq.com"))
    msg['To'] = f"{email_config_server_recv_user_name}"
    email_subject = ""
    if data_fetch_failed:
        email_subject = '大乐透开奖数据获取失败'
    elif list_prize_level[0] == 1 or list_prize_level[0] == 2:
        email_subject = f"您中了超巨奖!!!!  {list_prize_level[0]}等奖"
    elif list_prize_level[0] != 0:
        email_subject = f"您中了{list_prize_level[1]}"
    if is_out_dated and not data_fetch_failed:
        email_subject = f"临近截至日期了!!!"
    msg['Subject'] = Header(email_subject, 'UTF-8').encode()

    smtp_obj = smtplib.SMTP_SSL(email_config_server_domain, int(email_config_server_port))
    # smtp_obj.set_debuglevel(1)
    smtp_obj.login(user=email_config_server_user_name, password=email_config_server_user_pwd)
    smtp_obj.sendmail(email_config_server_user_name, email_config_server_recv_user_name, msg.as_string())
    smtp_obj.quit()


def check_outdated(period_nums, start_time):
    """

    :param period_nums: the period nums
    :param start_time: start_time like 2020_02_10
    :return: True is outdated False is valid
    """
    if period_nums <= 2:
        return True
    f_start_time = datetime.strptime(start_time, '%Y_%m_%d')
    gap_days = ((period_nums - 1) / 3) * 7 - 3
    ddl_time = f_start_time + timedelta(days=gap_days)
    out_date_log = f"ddl_time={ddl_time} now_time={f_start_time.now()}"
    print(out_date_log)
    write_exec_result_to_file(out_date_log)
    if f_start_time.now() >= ddl_time:
        return True
    return False


def fun_exec():
    with open(report_file_name, 'w', encoding='UTF-8'):
        pass
    write_message_header()
    global usr_input_code
    usr_input_code = os.environ['LT_INPUT_CODE']
    is_outdated = False
    if len(sys.argv) >= 3:
        # time_stamp = time.strftime("%Y_%m_%d_%H_%M_%S", time.localtime())
        term_period = sys.argv[1]
        start_time = sys.argv[2]
        start_period_nums = sys.argv[3]
        # print(f"time_stamp={time_stamp} start_time={start_time} term_period={term_period}")
        # is_outdated = check_outdated(period_nums=int(term_period), start_time=start_time)
    end_period_num = int(start_period_nums) + int(term_period) - 1
    print(f"实际截至有效期号:{end_period_num}")
    try:
        is_outdated = get_lottery_info_from_office(end_period_num)
        # need_send_email = True
        send_email_with_smtp(is_out_dated=is_outdated)
    except LotteryDataUnavailable:
        send_email_with_smtp(is_out_dated=False, data_fetch_failed=True)
        raise
    finally:
        # clean work, delete exec_result.html
        if os.path.exists(report_file_name):
            os.remove(report_file_name)


if __name__ == '__main__':
    print("测试打印打印打印打印..........")
    # os.environ['LT_INPUT_CODE'] = "04 16 27 28 29 + 04 09"
    print(os.environ['LT_INPUT_CODE'])
    print("测试打印打印结束结束..........")
    fun_exec()
    # print(requests.utils.get_environ_proxies("https://www.gdlottery.cn"))
