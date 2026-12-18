import {useState} from 'react'
import type {MouseEvent} from 'react'
import {Check,FolderOpen,Palette,HelpCircle,Link2,ShieldAlert} from 'lucide-react'
import {Button} from '@/components/ui/button'
import {StoragePage} from './StoragePage'
import {ThemeToggleIcon} from './ThemeToggleIcon'
import {McpTutorial} from './McpTutorial'

type Props={state:any;changingAppearance:boolean;onTheme:(event:MouseEvent<HTMLButtonElement>)=>void;
  onAccent:(id:string)=>void;onAction:(action:string)=>void;onConnect:()=>void;
  onImport:()=>void;onShowHidden?:(event:MouseEvent<HTMLButtonElement>)=>void;onDemo:()=>void;onTutorial:()=>void;mcpTutorialOpen:boolean;onMcpTutorialChange:(open:boolean)=>void;
  onStorageChanged:()=>Promise<any>;onPermissionChanged:(payload:any)=>Promise<any>;onError:(error:any)=>void}

export function SettingsPage({state,changingAppearance,onTheme,onAccent,onAction,onConnect,onImport,onShowHidden,onDemo,onTutorial,mcpTutorialOpen,onMcpTutorialChange,onStorageChanged,onPermissionChanged,onError}:Props){
  const [permissionBusy,setPermissionBusy]=useState(false)
  const allowExport=state.mcp_allow_export===true
  const togglePermission=async()=>{
    if(permissionBusy)return
    setPermissionBusy(true)
    try{await onPermissionChanged({mcp_allow_export:!allowExport})}
    catch(error){onError(error)}
    finally{setPermissionBusy(false)}
  }
  return <div className="page-shell settings-page">
    <header className="page-heading"><h2>设置</h2></header>
    <div className="settings-grid">
      <section className="settings-card">
        <header className="settings-card-heading"><h3><FolderOpen/>导出位置</h3></header>
        <div className="flex flex-wrap items-center gap-3">
          <input className="settings-path flex-1" readOnly aria-label="导出位置" value={state.export_dir}/>
          <Button size="sm" variant="outline" className="rounded-full shrink-0" onClick={()=>onAction('choose_output')}>选择文件夹</Button>
        </div>
      </section>
      <section className="settings-card">
        <header className="settings-card-heading"><h3><Link2/>数据来源</h3></header>
        <div className="flex flex-wrap gap-2">
          <Button className="rounded-full" onClick={onConnect}>连接微信</Button>
          <Button variant="outline" className="rounded-full" onClick={onImport}>打开已有备份</Button>
          <Button variant="outline" className="rounded-full" onClick={onShowHidden} disabled={!onShowHidden}>隐藏列表</Button>
          <Button variant="ghost" className="rounded-full" onClick={onDemo}>{state.library?.demo?'返回':'演示模式'}</Button>
        </div>
      </section>
      <section className="settings-card appearance-card">
        <header className="settings-card-heading"><h3><Palette/>外观</h3>
          <Button variant="ghost" size="sm" className="rounded-full gap-2 shrink-0" disabled={changingAppearance} aria-busy={changingAppearance} onClick={onTheme}>
            <ThemeToggleIcon dark={state.theme==='dark'}/>{state.theme==='dark'?'切换到浅色':'切换到深色'}
          </Button>
        </header>
        <div className="accent-grid">{state.accents?.map((item:any)=><button key={item.id} type="button" disabled={changingAppearance} onClick={()=>onAccent(item.id)} aria-pressed={state.accent===item.id} className="accent-choice">
          <span className="accent-swatch" style={{backgroundColor:item.color}}>{state.accent===item.id&&<Check className="w-3.5 h-3.5"/>}</span><span>{item.name}</span>
        </button>)}</div>
      </section>
      <section className="settings-card">
        <header className="settings-card-heading"><h3><ShieldAlert/>AI 助手权限</h3></header>
        <div className="space-y-3">
          <div className="flex items-start justify-between gap-4">
            <div className="min-w-0">
              <p className="text-sm font-medium">允许 AI 助手导出聊天记录</p>
              <p className="mt-1 text-xs leading-relaxed text-muted-foreground">
                默认关闭。开启后，连接到本机的 AI 助手可以把你指定的会话写成档案文件。
              </p>
            </div>
            <button type="button" role="switch" aria-checked={allowExport} aria-label="允许 AI 助手导出聊天记录"
              disabled={permissionBusy} onClick={()=>void togglePermission()}
              className={`relative mt-0.5 inline-flex h-6 w-11 shrink-0 items-center rounded-full transition-colors disabled:opacity-60 ${allowExport?'bg-primary':'bg-muted'}`}>
              <span className={`inline-block h-5 w-5 transform rounded-full bg-white shadow transition-transform ${allowExport?'translate-x-[22px]':'translate-x-0.5'}`}/>
            </button>
          </div>
          {allowExport?<div className="rounded-xl bg-amber-50 p-3 text-xs leading-relaxed text-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
            <strong className="block mb-1">已开启，请注意三件事：</strong>
            一次导出可能写入几百 MB，磁盘会真的被占用；文件只会写到你上面设置的导出位置，路径不可改；同名文件不会覆盖，会自动加序号。
            <span className="mt-1 block">用完之后建议关掉。</span>
          </div>:<p className="text-xs text-muted-foreground">
            关着的时候，AI 助手只能读，不能把内容写成文件。
          </p>}
        </div>
      </section>
      <StoragePage state={state} onChanged={onStorageChanged} onError={onError}/>
      <section className="settings-card settings-help">
        <header className="settings-card-heading"><h3><HelpCircle/>使用帮助</h3></header>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" className="rounded-full" onClick={onTutorial}>重新播放入门教程</Button>
          <McpTutorial open={mcpTutorialOpen} onOpenChange={onMcpTutorialChange}/>
          <Button variant="outline" className="rounded-full" onClick={()=>onAction('choose_diagnostics')}>导出诊断信息</Button>
        </div>
      </section>
    </div>
  </div>
}
