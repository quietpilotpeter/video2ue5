// Inlined by the page generator. No server, translation service or browser storage required.
const initialLanguage=/*INITIAL*/'auto';
let zh=initialLanguage==='auto' ? /^zh(?:-|$)/i.test(navigator.language) : initialLanguage==='zh-CN';
const t=(en,cn)=>zh ? cn : en;
function onLanguage(render){
  const toggle=document.getElementById('language');
  const fields=[];
  for(const attr of ['text','title','aria-label','alt']){
    const key='data-zh-'+attr;
    for(const el of document.querySelectorAll('['+key+']')){
      const english=attr==='text'?el.textContent:el.getAttribute(attr);
      fields.push(()=>{const value=t(english,el.getAttribute(key));
        if(attr==='text')el.textContent=value;else el.setAttribute(attr,value);
      });
    }
  }
  function apply(){
    document.documentElement.lang=t('en','zh-CN');
    toggle.textContent=t('中文','English');
    toggle.lang=t('zh-CN','en');
    toggle.title=t('Switch to Chinese','切换到英文');
    fields.forEach(update=>update());
    render();
  }
  toggle.onclick=()=>{zh=!zh;apply()};
  apply();
}
