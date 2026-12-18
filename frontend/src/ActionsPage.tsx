import {useCallback,useEffect,useState} from 'react'
import {Check,Clock,Inbox,RefreshCw,XCircle} from 'lucide-react'
import {Button} from '@/components/ui/button'
import {toast} from '@/components/ui/toast'
import {call} from './native'

const filters=[['all','全部'],['today','今日待办'],['pending','待判断'],['done','已处理'],['ignored','已忽略']] as const

const levelTone:Record<string,string>={
  P0:'bg-red-500/15 text-red-600 dark:text-red-400',
  P1:'bg-amber-500/15 text-amber-600 dark:text-amber-400',
  P2:'bg-black/[0.05] text-muted-foreground dark:bg-white/[0.06]',
}

// 规则给出的英文标签翻成人话，没收录的原样显示
const reasonLabel:Record<string,string>={
  'explicit-ask':'有人点名','question':'提问','signup':'报名/接龙','deadline':'有时限',
  'transfer':'转账','marketing':'推广','broadcast':'广播','mention-all':'@所有人',
  'reply-pending':'待回复','file':'文件','link':'链接',
}

const statusLabel:Record<string,string>={
  pending:'待判断',today:'今日待办',done:'已处理',ignored:'已忽略',
}

function when(value:number){
  if(!value)return ''
  const date=new Date(value*1000)
  if(Number.isNaN(date.getTime()))return ''
  const hh=String(date.getHours()).padStart(2,'0'),mm=String(date.getMinutes()).padStart(2,'0')
  if(date.toDateString()===new Date().toDateString())return `今天 ${hh}:${mm}`
  return `${date.getMonth()+1}/${date.getDate()} ${hh}:${mm}`
}

export function ActionsPage({onError}:{onError:(error:unknown)=>void}){
  const [status,setStatus]=useState<string>('all')
  const [items,setItems]=useState<any[]>([])
  const [summary,setSummary]=useState<any>({})
  const [loading,setLoading]=useState(true)
  const [scanning,setScanning]=useState(false)
  const [busy,setBusy]=useState('')

  const load=useCallback(async(next:string)=>{
    setLoading(true)
    try{
      const data=await call('actions_list',{status:next,limit:300})
      setItems(data.items||[])
      setSummary(data.summary||{})
    }catch(error){onError(error)}finally{setLoading(false)}
  },[onError])

  useEffect(()=>{void load(status)},[status,load])

  const scan=async()=>{
    setScanning(true)
    try{
      const data=await call('actions_scan',{hours:48,scope:'group',max_chats:40})
      toast.success(`扫描完成，新增 ${data.added} 条`,{description:`扫了 ${data.scanned_chats} 个群，命中 ${data.raw_hits} 条`})
      await load(status)
    }catch(error){
      toast.error('扫描未完成',{description:(error as Error).message})
    }finally{setScanning(false)}
  }

  const move=async(item:any,next:string)=>{
    setBusy(item.key)
    try{
      const data=await call('actions_update',{key:item.key,status:next})
      setSummary(data.summary||{})
      setItems(previous=>status==='all'
        ? previous.map(row=>row.key===item.key?{...row,status:next}:row)
        : previous.filter(row=>row.key!==item.key))
    }catch(error){
      toast.error('状态未更新',{description:(error as Error).message})
    }finally{setBusy('')}
  }

  return <div className="p-5 space-y-4">
    <div className="flex items-center justify-between gap-3 flex-wrap">
      <div className="flex items-center gap-1.5 flex-wrap" aria-label="待办状态">
        {filters.map(([id,label])=>{
          const count=id==='all'?(summary.total||0):(summary[id]||0)
          return <Button key={id} size="sm" variant={status===id?'default':'ghost'} className="rounded-full" aria-pressed={status===id} onClick={()=>setStatus(id)}>
            {label}<span className="ml-1.5 text-[11px] opacity-70">{count}</span>
          </Button>
        })}
      </div>
      <Button size="sm" variant="outline" className="rounded-full" disabled={scanning} onClick={scan}>
        <RefreshCw className={`w-3.5 h-3.5 mr-1.5 ${scanning?'animate-spin':''}`}/>{scanning?'扫描中…':'扫描最近 48 小时'}
      </Button>
    </div>

    <p className="text-xs text-muted-foreground">规则粗筛出来的候选，不是确认的待办。每条都标了它为什么被挑中。</p>

    {loading
      ?<div className="rounded-xl bg-card p-6 text-[13px] text-muted-foreground">读取中…</div>
      :items.length
        ?<div className="space-y-2">{items.map(item=><div key={item.key} className="rounded-xl bg-card p-4 space-y-2">
            <div className="flex items-start gap-2">
              <span className={`shrink-0 rounded-md px-1.5 py-0.5 text-[11px] font-semibold ${levelTone[item.priority]||levelTone.P2}`}>{item.priority||'—'}</span>
              <div className="min-w-0 flex-1 space-y-1">
                <div className="flex items-baseline gap-2 text-[13px]">
                  <span className="font-medium truncate">{item.chat||'未知会话'}</span>
                  {item.sender&&<span className="text-muted-foreground truncate">{item.sender}</span>}
                  {status==='all'&&<span className="shrink-0 rounded-full bg-black/[0.05] px-1.5 py-0.5 text-[10px] text-muted-foreground dark:bg-white/[0.06]">{statusLabel[item.status]||item.status}</span>}
                  <span className="ml-auto shrink-0 text-[11px] text-muted-foreground/70">{when(item.time)}</span>
                </div>
                <p className="text-[13px] leading-relaxed whitespace-pre-wrap break-words">{item.text}</p>
                {!!(item.reasons&&item.reasons.length)&&<div className="flex flex-wrap gap-1.5 pt-0.5">
                  {item.reasons.map((reason:string)=><span key={reason} className="rounded-full bg-black/[0.05] dark:bg-white/[0.06] px-2 py-0.5 text-[11px] text-muted-foreground">{reasonLabel[reason]||reason}</span>)}
                </div>}
              </div>
            </div>
            <div className="flex items-center gap-1.5 pt-1">
              {item.status!=='today'&&<Button size="sm" variant="outline" className="rounded-full h-7 text-xs" disabled={busy===item.key} onClick={()=>move(item,'today')}><Clock className="w-3 h-3 mr-1"/>转今日</Button>}
              {item.status!=='done'&&<Button size="sm" variant="outline" className="rounded-full h-7 text-xs" disabled={busy===item.key} onClick={()=>move(item,'done')}><Check className="w-3 h-3 mr-1"/>已处理</Button>}
              {item.status!=='ignored'&&<Button size="sm" variant="ghost" className="rounded-full h-7 text-xs" disabled={busy===item.key} onClick={()=>move(item,'ignored')}><XCircle className="w-3 h-3 mr-1"/>忽略</Button>}
            </div>
          </div>)}</div>
        :<div className="rounded-xl bg-card p-10 text-center space-y-2">
            <Inbox className="w-6 h-6 mx-auto text-muted-foreground/50"/>
            <p className="text-[13px] text-muted-foreground">{status==='all'?'还没有候选记录，点右上角扫描一次。':'这个状态里没有条目。'}</p>
          </div>}
  </div>
}
