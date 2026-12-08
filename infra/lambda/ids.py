"""IDS: wykrywa skanery portow w VPC Flow Logs (odrzucone polaczenia).
IPS: wykryte adresy trafiaja na liste blokad AWS WAF. Lista zawiera tylko adresy z okna
WINDOW_HOURS, wiec blokada wygasa sama, gdy adres przestaje skanowac.
"""
import ipaddress
import json
import logging
import os
import time

import boto3

logger = logging.getLogger()
logger.setLevel(logging.INFO)

logs = boto3.client('logs')
waf = boto3.client('wafv2')

QUERY = """fields srcAddr, dstPort
| filter action = "REJECT"
| stats count(*) as odrzucone, count_distinct(dstPort) as porty by srcAddr
| filter odrzucone >= {min_rejects}
| sort odrzucone desc
| limit 1000"""


def run_query(log_group, hours, min_rejects):
    now = int(time.time())
    query_id = logs.start_query(
        logGroupName=log_group, startTime=now - hours * 3600, endTime=now,
        queryString=QUERY.format(min_rejects=int(min_rejects)))['queryId']
    for _ in range(60):
        result = logs.get_query_results(queryId=query_id)
        if result['status'] in ('Complete', 'Failed', 'Cancelled', 'Timeout'):
            break
        time.sleep(1)
    if result['status'] != 'Complete':
        raise RuntimeError(f"Zapytanie Logs Insights: {result['status']}")
    return [{f['field']: f['value'] for f in row} for row in result['results']]


def is_public_ipv4(value):
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        return False
    return ip.version == 4 and ip.is_global


def update_blocklist(name, ip_set_id, addresses):
    for _ in range(5):
        current = waf.get_ip_set(Name=name, Scope='REGIONAL', Id=ip_set_id)
        try:
            waf.update_ip_set(Name=name, Scope='REGIONAL', Id=ip_set_id,
                              Addresses=addresses, LockToken=current['LockToken'],
                              Description='Adresy IP wykryte przez IDS (skanowanie portow).')
            return set(current['IPSet']['Addresses'])
        except waf.exceptions.WAFOptimisticLockException:
            time.sleep(1)
    raise RuntimeError('Nie udalo sie zaktualizowac listy blokad WAF.')


def handler(event, context):
    rows = run_query(os.environ['FLOW_LOG_GROUP'], int(os.environ['WINDOW_HOURS']), os.environ['MIN_REJECTS'])
    scanners = [r for r in rows if is_public_ipv4(r.get('srcAddr', ''))]

    for r in scanners[:20]:
        logger.info(json.dumps({'wykryto_skaner': r['srcAddr'], 'odrzucone': int(r['odrzucone']),
                                'porty': int(r['porty'])}))

    summary = {'wykryte_skanery': len(scanners)}
    ip_set_id = os.environ.get('IP_SET_ID', '')
    if ip_set_id:
        addresses = sorted(f"{r['srcAddr']}/32" for r in scanners)
        before = update_blocklist(os.environ['IP_SET_NAME'], ip_set_id, addresses)
        summary['zablokowane'] = len(addresses)
        summary['nowe_blokady'] = len(set(addresses) - before)
        summary['zdjete_blokady'] = len(before - set(addresses))
    logger.info(json.dumps(summary))
    return summary
