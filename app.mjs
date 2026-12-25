const preview=document.querySelector('.demo-preview');
const dialog=document.querySelector('#demo-dialog');
const video=dialog.querySelector('video');
preview.addEventListener('click',e=>{
  if(!dialog.showModal||e.ctrlKey||e.metaKey||e.shiftKey||e.altKey)return;
  e.preventDefault();
  dialog.showModal();
  if(!video.src)video.src=preview.href;
  video.play().catch(()=>{});
});
dialog.addEventListener('close',()=>video.pause());
dialog.addEventListener('click',e=>{
  if(e.target===dialog)dialog.close();
});
