
document.querySelectorAll('.tab').forEach(function(t){
  t.addEventListener('click',function(){
    document.querySelectorAll('.tab').forEach(function(x){x.classList.remove('active');});
    document.querySelectorAll('.page').forEach(function(x){x.classList.remove('active');});
    t.classList.add('active');
    document.getElementById('page-'+t.dataset.tab).classList.add('active');
    document.querySelector('.content').scrollTop=0;
  });
});
function openTri(){document.getElementById('triModal').classList.add('show');}
function closeTri(){document.getElementById('triModal').classList.remove('show');}
/* 设计稿：所有按钮点击给一个占位反馈（真实落地后接对应功能） */
var _tt;
function showToast(msg){
  var el=document.getElementById('toast');
  el.textContent=msg; el.classList.add('show');
  clearTimeout(_tt); _tt=setTimeout(function(){el.classList.remove('show');},1100);
}
function openModal(id){document.getElementById(id).classList.add('show');}
function closeModal(id){document.getElementById(id).classList.remove('show');}
/* tab切换 */
document.querySelectorAll('.tab').forEach(function(t){
  t.addEventListener('click',function(){
    var tab=t.getAttribute('data-tab');
    document.querySelectorAll('.tab').forEach(function(x){x.classList.remove('active');});
    t.classList.add('active');
    document.querySelectorAll('.page').forEach(function(p){p.classList.remove('active');});
    document.getElementById('page-'+tab).classList.add('active');
  });
});
document.querySelectorAll('.btn:not([onclick])').forEach(function(b){
  b.addEventListener('click',function(){
    showToast('「'+b.textContent.trim()+'」（演示，落地后接对应功能）');
  });
});
/* 下拉框占位反馈 */
document.querySelectorAll('.combo').forEach(function(c){
  c.addEventListener('click',function(){
    showToast('下拉选择（演示）：'+c.querySelector('.cv').textContent.trim());
  });
});
/* ===== 左键 / 右键 双操作：拆分按钮 + 右键上下文菜单 ===== */
var ICO={
  rect:'<svg viewBox="0 0 24 24"><rect x="3" y="6" width="18" height="13" rx="2"/><path d="M9 3h6M8 11l5 4 5-4"/></svg>',
  grid:'<svg viewBox="0 0 24 24"><rect x="3.5" y="3.5" width="17" height="17" rx="2"/><path d="M3.5 9.5h17M9.5 3.5v17"/></svg>',
  cross:'<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="7"/><path d="M12 1v5M12 18v5M1 12h5M18 12h5"/></svg>',
  list:'<svg viewBox="0 0 24 24"><path d="M4 6h16M4 12h16M4 18h16"/></svg>',
  play:'<svg viewBox="0 0 24 24"><path d="M7 5l12 7-12 7z"/></svg>',
  gear:'<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M5 5l2 2M17 17l2 2M19 5l-2 2M7 17l-2 2"/></svg>',
  clear:'<svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg>'
};
var MENUS={
  manual:[
    {t:'手动框选小地图',icon:ICO.rect,k:'左键',act:'manual'},
    {sep:1},
    {t:'小地图三模板管理…',icon:ICO.grid,k:'▾/右键',act:'tri'}
  ],
  winbind:[
    {t:'绑定当前窗口',icon:ICO.cross,k:'左键',act:'绑定当前窗口'},
    {sep:1},
    {t:'已绑定窗口列表',icon:ICO.list,k:'▾/右键',act:'已绑定窗口列表（最多10个）'}
  ],
  play:[
    {t:'播放动作',icon:ICO.play,k:'左键',act:'播放动作'},
    {sep:1},
    {t:'录制管理…（删除 / 改名 / 排序）',icon:ICO.gear,k:'▾/右键',act:'录制管理'}
  ],
  colorslot:[
    {t:'重新取色',icon:ICO.cross,k:'左键',act:'取色'},
    {sep:1},
    {t:'清除颜色',icon:ICO.clear,k:'右键',danger:1,act:'清除颜色'}
  ],
  pathbox:[
    {t:'选择图片',icon:ICO.rect,k:'左键',act:'选择图片'},
    {sep:1},
    {t:'清空路径（含永久副本）',icon:ICO.clear,k:'右键',danger:1,act:'清空路径'}
  ]
};
var ctx=document.getElementById('ctx');
function buildMenu(name){
  var items=MENUS[name]||[];var h='';
  items.forEach(function(it){
    if(it.sep){h+='<div class="msep"></div>';}
    else{h+='<div class="mi'+(it.danger?' danger':'')+'" data-act="'+(it.act||'')+'">'+it.icon+'<span>'+it.t+'</span><span class="k">'+(it.k||'')+'</span></div>';}
  });
  ctx.innerHTML=h;
  ctx.querySelectorAll('.mi').forEach(function(mi){
    mi.addEventListener('click',function(){
      var a=mi.getAttribute('data-act');
      if(a==='tri'){closeMenu();openTri();}
      else{closeMenu();showToast('「'+a+'」（演示）');}
    });
  });
}
function openMenuAt(x,y,name){
  buildMenu(name);ctx.classList.add('show');
  var w=ctx.offsetWidth||184,h=ctx.offsetHeight||60;
  if(x+w>window.innerWidth-8)x=window.innerWidth-w-8;
  if(y+h>window.innerHeight-8)y=y-h;
  ctx.style.left=x+'px';ctx.style.top=y+'px';
}
function closeMenu(){ctx.classList.remove('show');}
/* 拆分按钮：主体左键=主操作，箭头左键=开菜单 */
document.querySelectorAll('.smain').forEach(function(b){
  b.addEventListener('click',function(e){
    if(b.getAttribute('data-menu')){e.stopPropagation();}
    showToast('「'+b.getAttribute('data-main')+'」（演示）');
  });
});
document.querySelectorAll('.sarrow').forEach(function(a){
  a.addEventListener('click',function(e){
    e.stopPropagation();
    var r=a.getBoundingClientRect();
    openMenuAt(r.left, r.bottom+2, a.getAttribute('data-menu'));
  });
});
/* 右键统一弹上下文菜单（拆分按钮 / 下拉框 / 取色槽 / 路径框） */
document.querySelectorAll('[data-menu]').forEach(function(el){
  el.addEventListener('contextmenu',function(e){
    e.preventDefault();e.stopPropagation();
    openMenuAt(e.clientX,e.clientY,el.getAttribute('data-menu'));
  });
});
document.addEventListener('click',function(e){
  if(!e.target.closest('.ctx') && !e.target.closest('.sarrow')){closeMenu();}
});
document.addEventListener('contextmenu',function(e){
  if(!e.target.closest('[data-menu]') && !e.target.closest('.ctx')){closeMenu();}
});
/* 复选框点击反馈 */
document.querySelectorAll('.chk input').forEach(function(c){
  c.addEventListener('change',function(){
    var label=c.closest('.chk').textContent.trim();
    showToast(label+'：'+(c.checked?'已开启':'已关闭'));
  });
});
/* 聊天频道：删除 / 添加 */
function delChannel(btn){
  var box=btn.closest('.chan');
  if(box){box.remove();showToast('已删除该频道');}
}
function addChannel(){
  var sel=document.querySelector('#page-chat select');
  var name=sel.value;
  if(!sel||name.indexOf('选择要添加')===0){showToast('请先在下拉里选一个频道名');return;}
  var list=document.querySelector('#page-chat .chanlist');var div=document.createElement('div');
  div.className='chan';
  div.style.cssText='border-bottom:1px solid #e8e8e8;padding:6px 0 8px';
  div.innerHTML=
    '<div style="display:flex;align-items:center;gap:10px;margin-bottom:6px;flex-wrap:wrap">'+
      '<b style="font-size:12.5px">'+name+'</b>'+
      '<label class="chk" style="margin:0"><input type="checkbox"><span class="box"><svg viewBox="0 0 24 24"><path d="M5 12l4.5 4.5L19 7"/></svg></span>开启</label>'+
      '<label class="chk" style="margin:0"><input type="checkbox"><span class="box"><svg viewBox="0 0 24 24"><path d="M5 12l4.5 4.5L19 7"/></svg></span><span class="red">报警</span></label>'+
      '<label class="chk" style="margin:0"><input type="checkbox"><span class="box"><svg viewBox="0 0 24 24"><path d="M5 12l4.5 4.5L19 7"/></svg></span><span style="color:#FF9800">关键词报警</span></label>'+
      '<label class="chk" style="margin:0"><input type="checkbox"><span class="box"><svg viewBox="0 0 24 24"><path d="M5 12l4.5 4.5L19 7"/></svg></span>AI回复</label>'+
      '<button class="btn" style="margin-left:auto;height:24px;padding:0 8px;font-size:11px;background:#FFEBEE;color:#C62828;border-color:#EF9A9A" onclick="delChannel(this)">删除</button>'+
    '</div>'+
    '<div style="display:flex;justify-content:space-between;color:var(--text-3);font-size:10px;margin-bottom:2px"><span>关键词设置（命中次数）</span><span>AI回复记录</span></div>'+
    '<div style="margin-bottom:2px"><input class="inp" style="height:22px;font-size:11px;width:90px" placeholder="关键词"> <span style="color:var(--text-3);font-weight:600">×0次</span> <button class="btn" style="height:22px;padding:0 8px;font-size:10.5px;flex:1" onclick="openAiLog(this.closest(\'div\').querySelector(\'input\').value||\'(未填关键词)\')">AI回复记录</button></div>'+
    '<div style="margin-bottom:2px"><input class="inp" style="height:22px;font-size:11px;width:90px" placeholder="关键词"> <span style="color:var(--text-3);font-weight:600">×0次</span> <button class="btn" style="height:22px;padding:0 8px;font-size:10.5px;flex:1" onclick="openAiLog(this.closest(\'div\').querySelector(\'input\').value||\'(未填关键词)\')">AI回复记录</button></div>'+
    '<div><input class="inp" style="height:22px;font-size:11px;width:90px" placeholder="关键词"> <span style="color:var(--text-3);font-weight:600">×0次</span> <button class="btn" style="height:22px;padding:0 8px;font-size:10.5px;flex:1" onclick="openAiLog(this.closest(\'div\').querySelector(\'input\').value||\'(未填关键词)\')">AI回复记录</button></div>';
  list.appendChild(div);
  showToast('已添加频道：'+name);
}
function queryAiLog(){
  var d=document.getElementById('aiLogDays').value||7;
  document.getElementById('aiLogStat').textContent='关键词：「'+document.getElementById('aiLogKw').value+'」 · 共命中3次 · 最近'+d+'天';
  showToast('已查询最近'+d+'天的记录');
}
function openAiLog(kw){
  document.getElementById('aiLogKw').value=kw;
  document.getElementById('aiLogStat').textContent='关键词：「'+kw+'」 · 共命中3次 · 最近7天';
  openModal('aiLogModal');
}
