function EvenKey(){
 ns4 = (document.layers) ? true : false;
 ie4 = (document.all) ? true : false;

 document.onkeydown = keyDown;
 if(ns4)
  document.captureEvents(Event.KEYDOWN);
}

function keyDown(e){
 var intKey = 0;
 e= (window.event)? event : e;
 intKey = (e.keyCode)? e.keyCode: e.charCode;
 if (intKey == 13) LoginSubmit();
}

function Login(){
 getContent('','/cgi-bin/login.cgi?webmaster',"function:showLogin");
}

function showLogin(msg){
	msg = msg.split("\n");
	window.document.getElementById('data').innerHTML = '<INPUT id=\"Users\" value=\"'+msg[0]+'\" type=hidden>';
 setTimeout(function(){document.getElementById("UserName").focus();},10);
}

function LoginSubmit(){
 var data = document.getElementById("Users").value;
 data = data.split(":");

 var UserName = document.getElementById("UserName").value;
 var UserPasswd = document.getElementById("UserPasswd").value;

 if((UserName==data[0])&&(UserPasswd==data[1])){
  document.cookie = "2L:CH3HNAS"
  location.replace ('index.html');
 } else {
  document.getElementById("UserName").value = '';
  document.getElementById("UserPasswd").value = '';
  alert(getWord("login_unauthorized"));
  setTimeout(function(){document.getElementById("UserName").focus();},10);
  return false;
 }
}
