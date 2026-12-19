(function(){
  var d=document,m=d.querySelector('.menu-btn'),n=m&&m.closest('.top').querySelector('nav.main');
  if(m&&n){m.addEventListener('click',function(){var o=n.classList.toggle('open');m.setAttribute('aria-expanded',o)});}
  var f=d.getElementById('q'),s=d.getElementById('fam'),t=d.getElementById('rows'),c=d.getElementById('cnt');
  function run(){
    if(!t)return;var q=(f&&f.value||'').trim().toLowerCase(),fam=s&&s.value||'',n=0;
    [].forEach.call(t.rows,function(r){
      var ok=(!q||r.textContent.toLowerCase().indexOf(q)>-1)&&(!fam||r.getAttribute('data-f')===fam);
      r.style.display=ok?'':'none';if(ok)n++;
    });
    if(c)c.textContent=c.getAttribute('data-rows').replace('{a}',n.toLocaleString('fa-IR')).replace('{b}',t.rows.length.toLocaleString('fa-IR'));
  }
  if(f)f.addEventListener('input',run);if(s)s.addEventListener('change',run);
})();