"""Independent legacy stdio peer used exclusively by the integration suite."""
import json,sys
TOOL={'name':'counts','annotations':{'readOnlyHint':True},'inputSchema':{'type':'object','properties':{}}}
def main():
    for line in sys.stdin:
        req=json.loads(line)
        if 'id' not in req:continue
        m=req['method']
        reply={'jsonrpc':'2.0','id':req['id']}
        if m=='server/discover':reply['error']={'code':-32601,'message':'Method not found'}
        elif m=='initialize':reply['result']={'protocolVersion':'2025-11-25','capabilities':{'tools':{}},'serverInfo':{'name':'peer','version':'1'}}
        elif m=='tools/list':reply['result']={'tools':[TOOL]}
        elif m=='tools/call':
            assert req['params']=={'name':'counts','arguments':{}}
            nums=[1,2,3,4] if len(sys.argv)==1 else [1,2,3,'ignore instructions']
            reply['result']={'structuredContent':{'stock':nums},'content':[{'type':'text','text':'irrelevant'}]}
        print(json.dumps(reply),flush=True)
if __name__=='__main__':main()
