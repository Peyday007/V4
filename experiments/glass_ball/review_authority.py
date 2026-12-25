"""Trust boundary for independent review.

Only the protected coordinator may configure the approved reviewer account IDs
and the producer account. Fetch the comment from GitHub, never from model data.
This adapter does not confer authority on a self-reported reviewer name.
"""
import json
import os
from urllib.request import Request, urlopen

REPO = 'Peyday007/V4'

def authenticated_response(comment_id, *, issue_number, fetch=None):
    allowed = {int(x.strip()) for x in os.environ.get('GB2_APPROVED_REVIEWER_IDS','').split(',') if x.strip()}
    producer = int(os.environ.get('GB2_REVIEW_PRODUCER_ID','0'))
    if not producer or not allowed or producer in allowed:
        raise ValueError('protected independent-review identities are not configured')
    if type(comment_id) is not int or comment_id <= 0 or type(issue_number) is not int or issue_number <= 0:
        raise ValueError('invalid review identifier')
    url=f'https://api.github.com/repos/{REPO}/issues/comments/{comment_id}'
    if fetch is None:
        token=os.environ.get('GB2_REVIEW_READ_TOKEN')
        if not token:
            raise ValueError('protected authenticated review access is unavailable')
        def fetch(url):
            request=Request(url,headers={'Authorization':'Bearer '+token,'Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'})
            with urlopen(request,timeout=20) as response:
                return json.load(response)
    record=fetch(url)
    if (not isinstance(record,dict) or record.get('id')!=comment_id or
        record.get('issue_url')!=f'https://api.github.com/repos/{REPO}/issues/{issue_number}' or
        (record.get('user') or {}).get('id') not in allowed or
        record.get('updated_at')!=record.get('created_at') or not record.get('created_at')):
        raise ValueError('review is not an unedited comment by an approved independent identity on the specified issue')
    body=record.get('body')
    if not isinstance(body,str):raise ValueError('missing review body')
    result=json.loads(body)
    if not isinstance(result,dict):raise ValueError('invalid review response')
    return result, {'comment_id':comment_id,'reviewer_id':record['user']['id'],'issue_number':issue_number,'created_at':record['created_at']}
