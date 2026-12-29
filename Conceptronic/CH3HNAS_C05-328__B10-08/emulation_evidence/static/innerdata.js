// ********************** Setup System Function Start ********************** //
function GetIdelTime(){
 showBackgroundImage('wait_message');
 getContent('','/cgi-bin/setup.cgi?IdleTime','function:ShowIdleTime');
}

function ShowIdleTime(msg){
	msg = msg.split("\n");
	var data = new Array("300000","600000","900000","1200000","1500000","1800000");
 var idletime = window.document.getElementById('idletime');
 start = '<select id="TimeSelect">';
 end = '</select>';
 for (i=0; i<data.length && data[i] != "" ; i++){
  str = data[i] / 1000 / 60;

  if (data[i]==msg[0])
   select = '<option value='+data[i]+' selected>'+str+'</option>';
  else
   select = '<option value='+data[i]+'>'+str+'</option>';

  start += select;
 }
 start += end;
 start += '&nbsp;&nbsp;'+getWord("message_idletime_unit");
 idletime.innerHTML = start;
 hiddenBackgroundImage('wait_message');
}

function ChgAdminSetting(){
 var re=/[\S\w]+/;
 var data = new Array("Password_0","Password_1");

 var Password_0 = document.getElementById('Password_0').value;
 var Password_1 = document.getElementById('Password_1').value;

 if(Password_0!=Password_1){
  setTimeout(function(){document.getElementById('Password_1').focus();document.getElementById('Password_1').select();},10);
  alert(getWord("message_value_error"));
  return false;
 }

 if((Password_0=='')&&(Password_1=='')){
  Password_0 = 'NaN';
  Password_1 = 'NaN';
 }

 for (i=0; i<data.length && data[i] != "" ; i++){
  object = document.getElementById(data[i]);
  eval('data['+i+']=Password_'+i);
  value = data[i];

  if (! Check_Data(value)){
   setTimeout(function(){object.focus();object.select();},10);
   alert(getWord("message_only_english"));
   return false;
  }

  if (! CheckStartChar(value)){
   setTimeout(function(){object.focus();object.select();},10);
   alert(getWord("message_only_english_start"));
   return false;
  }

  if (! AdminPassword(value)){
   if(len=="short")
    alert(getWord("message_input_account"));
   else
    alert(getWord("message_only_english"));

   setTimeout(function(){object.focus();object.select();},10);
   return false;
  }
 }

 var idletime = document.getElementById('TimeSelect').value
 showBackgroundImage('wait_message');
 getContent('','/cgi-bin/setup.cgi?ToolsAdmin&'+Password_0+'&'+idletime,'function:ModifySystemOK:'+Password_0);
}

function GetFirmwareData(){
 showBackgroundImage('wait_message');
 getContent('','/cgi-bin/setup.cgi?GetFirmwareData','function:ShowFirmwareData');
}

function ShowFirmwareData(msg){
	msg = msg.split("\n");
 var data = new Array("version","date");
 for (i=0; i<data.length && data[i] != "" ; i++){
  document.getElementById(data[i]).innerHTML = msg[i];
 }
 hiddenBackgroundImage('wait_message');
}

function ModifySystemOK(msg,value){
 hiddenBackgroundImage('wait_message');
 if(value=='NaN')
  GetIdelTime();
 else
 	Logout();
}

function ConfigLoadSetting(){
 var ppp = getParameter('path');
 if(ppp==null)
  ppp='';

 if(ppp.indexOf("/tmp/") != -1){
 	showBackgroundImage('wait_message');
  getContent('','/cgi-bin/setup.cgi?UpLoadConfig&'+ppp,"function:ConfigLoadSettingFinish");
 }
}

function ConfigLoadSettingFinish(msg){
 if(msg.indexOf("OK") != -1){
  alert(getWord("tools_system_load_configuration_finish_msg")+'\n'+getWord("tools_system_reboot_title"));
  location.replace ('tool_reboot.htm');
 } else {
  alert(getWord("tools_firmware_upgrade_not_finish"));
  hiddenBackgroundImage('wait_message');
 }
}

function reboot(){
 location.replace ('tool_reboot.htm');
}

function SaveConfig(){
 showBackgroundImage('wait_message');
 getContent('','/cgi-bin/setup.cgi?SaveConfig',"function:SaveConfigOK");
}

function SaveConfigOK(msg){
 ShowSaveConfigWindow('SaveConfigContent',msg)
 hiddenBackgroundImage('wait_message');
 //con_filename=msg;
 //parselimit=parselimit[0]*60+parselimit[1]*1
 //DownloadConfig();
}

var limit="0:01"
var parselimit=limit.split(":")
var con_filename="";

function DownloadConfig(){
 if (parselimit==1){
  hiddenBackgroundImage('wait_message');
  parent.window.location.href=con_filename;
 }else{
  parselimit-=1
  setTimeout("DownloadConfig()",1000)
 }
}

function shutdown(){
 if(confirm(getWord("tools_system_shutdown_confirm")))
  getContent('','/cgi-bin/setup.cgi?shutdown',"function:shutdownOK");
}

function shutdownOK(){
	Logout();
 return;
}

function UpLoadConfigAction(){
 var filename = document.getElementById("UpLoadConfig").value;
 if (filename==""){
  alert(getWord("message_cannot_empty"));
  return false;
 } else
  showBackgroundImage('ShowUpLoadFile')
}

// ********************** Setup System Function End ************************ //

// ********************** Firmware Upgrade Function Start ************************ //

function UpLoadFile(){
 var filename = document.getElementById("UploadFile").value;
 if (filename==""){
  alert(getWord("message_cannot_empty"));
  return false;
 }
 showBackgroundImage('ShowUpLoadFile')
}

function Decompression(){
 showBackgroundImage('Kernel_upgrade');
 getContent('','/cgi-bin/setup.cgi?Kernel_upgrade&'+ppp,"function:Kernel_upgrade");
}

function Kernel_upgrade(msg){
 hiddenBackgroundImage('Kernel_upgrade');
 if(msg.indexOf('finish')!=-1){
  window.document.getElementById("Kernel_upgrade").innerHTML = "&nbsp;&nbsp;&nbsp;&nbsp;OK";
  finish=1;
 } else if(msg.indexOf('error')!=-1){
  window.document.getElementById("Kernel_upgrade").innerHTML = "&nbsp;&nbsp;&nbsp;&nbsp;<font color=darkred>MD5 check error !!!</font>";
 } else {
  window.document.getElementById("Kernel_upgrade").innerHTML = "&nbsp;&nbsp;&nbsp;&nbsp;don't need upgrade";
 }
 showBackgroundImage('Bootfs_upgrade');
 getContent('','/cgi-bin/setup.cgi?Bootfs_upgrade&'+ppp,"function:Bootfs_upgrade");
}

function Bootfs_upgrade(msg){
 hiddenBackgroundImage('Bootfs_upgrade');
 if(msg.indexOf('finish')!=-1){
  window.document.getElementById("Bootfs_upgrade").innerHTML = "&nbsp;&nbsp;&nbsp;&nbsp;OK";
  finish=1;
 } else if(msg.indexOf('error')!=-1){
  window.document.getElementById("Bootfs_upgrade").innerHTML = "&nbsp;&nbsp;&nbsp;&nbsp;<font color=darkred>MD5 check error !!!</font>";
 } else {
  window.document.getElementById("Bootfs_upgrade").innerHTML = "&nbsp;&nbsp;&nbsp;&nbsp;don't need upgrade";
 }
 showBackgroundImage('FileSystem_upgrade');
 getContent('','/cgi-bin/setup.cgi?FileSystem_upgrade&'+ppp,"function:FileSystem_upgrade");
}

function FileSystem_upgrade(msg){
 hiddenBackgroundImage('FileSystem_upgrade');
 if(msg.indexOf('finish')!=-1){
  window.document.getElementById("FileSystem_upgrade").innerHTML = "&nbsp;&nbsp;&nbsp;&nbsp;OK";
  finish=1;
 } else if(msg.indexOf('error')!=-1){
  window.document.getElementById("FileSystem_upgrade").innerHTML = "&nbsp;&nbsp;&nbsp;&nbsp;<font color=darkred>MD5 check error !!!</font>";
 } else {
  window.document.getElementById("FileSystem_upgrade").innerHTML = "&nbsp;&nbsp;&nbsp;&nbsp;don't need upgrade";
 }
 if (finish==1)
  document.getElementById("Upgrade_Finish").innerHTML = '<div id=List><fieldset><legend>'+getWord("tools_firmware_upgrade_finish")+'</legend><div class=FS_Panel><table cellspacing=0 cellpadding=0 border=0><tr><td class=content_value4>'+getWord("tools_firmware_upgrade_finish_msg")+'</td><td class=content_value3><button class=BtnSubmit3 onclick=\"reboot()\">'+getWord("button_restart")+'</button></td></tr></table></div></fieldset></div>';
}

function getParameter(parameterName) {
	var strQuery = location.search.substring(1);
	var paramName = parameterName + "=";
	if (strQuery.length > 0) {
		begin = strQuery.indexOf(paramName);
		if (begin != -1) {
			begin += paramName.length;
		end = strQuery.indexOf("&" , begin);
		if ( end == -1 ) end = strQuery.length
			return unescape(strQuery.substring(begin, end));
		}
		return "null";
	}
}

// ********************** Firmware Upgrade Function End ************************** //

// ********************** FTP Function Start ********************** //

function getFTPStatus(){
 showBackgroundImage('wait_message');
 getContent('','/cgi-bin/ftp.cgi?UsersData',"function:showFTPUsersData");
}

function showFTPUsersData(msg){
 msg = msg.split("\n");
 window.document.getElementById('UsersData').innerHTML = '<INPUT id=\"Users\" value=\"'+msg[0]+'\" type=hidden>';
 getContent('','/cgi-bin/ftp.cgi?SecurityData',"function:showFTPSecurityData");
}

function showFTPSecurityData(msg){
 msg = msg.split("\n");
 var str = '';
 for(i=0; i<msg.length && msg[i] != "" ; i++){
  var data = msg[i].split("^");
  str += '<INPUT id=\"'+data[0]+'\" value=\"'+data[1]+'\" type=hidden>';
 }
 window.document.getElementById('SecurityData').innerHTML = str;
 getContent('','/cgi-bin/ftp.cgi?USBData',"function:showFTPUSBData");
}

function showFTPUSBData(msg){
 msg = msg.split("\n");
 window.document.getElementById('USBData').innerHTML = '<INPUT id=\"USBFolderData\" value=\"'+msg[0]+'\" type=hidden>';
 getContent('','/cgi-bin/ftp.cgi?ftp_state',"function:showFTPStatus");
}

function showFTPStatus(msg){
 msg = msg.split("\n");

 if(msg[0].indexOf("ON") != -1){
  document.getElementById("status_enable").checked=true;
  document.getElementById("status_disable").checked=false;
 } else {
  document.getElementById("status_enable").checked=false;
  document.getElementById("status_disable").checked=true;
 }

 var PassivePort = msg[1].split("^");
 document.getElementById("PasvPort_1").value=PassivePort[0];
 document.getElementById("PasvPort_2").value=PassivePort[1];

 document.getElementById("Port").value=msg[5];

 if(msg[2].indexOf('YES')!=-1){
  document.getElementById("Allow_Anon_Enable").checked=true;
  document.getElementById("Allow_Anon_Disable").checked=false;
 } else {
  document.getElementById("Allow_Anon_Enable").checked=false;
  document.getElementById("Allow_Anon_Disable").checked=true;
 }

 if(msg[3].indexOf('YES')!=-1){
  document.getElementById("Anon_Access_ReadWrite").checked=true;
  document.getElementById("Anon_Access_Read").checked=false;
 } else {
  document.getElementById("Anon_Access_ReadWrite").checked=false;
  document.getElementById("Anon_Access_Read").checked=true;
 }

 window.document.getElementById('HDD_STATUS').innerHTML = '<INPUT id=HDDSTATUS value=\"'+msg[4]+'\" type=hidden>';
 getContent('','/cgi-bin/ftp.cgi?FolderList',"function:showFTPFolderList");
}

function showFTPFolderList(msg){
 var FolderList = msg.split("\n");
 var opts = "<select size=\"7\" id=\"FolderSelect\" style=\"width: 200px;\" onChange=\"FTPFolderSelect()\">";

 for(i=0; i<FolderList.length && FolderList[i] != "" ; i++){
  opts += "<option value='"+FolderList[i]+"'>"+FolderList[i]+"</option>";
 }
 opts+="</select>"
 document.getElementById("FolderList").innerHTML=opts;
 window.document.getElementById('OLD_FOLDER').innerHTML = '<INPUT id=FolderName value=\"\" type=hidden>';
 getContent('','/cgi-bin/ftp.cgi?DiskStatus',"function:FTPFolderControl");
}

function FTPFolderControl(msg){
 if(msg.indexOf('Extra')!=-1){
  var data = new Array("FTPFolderCreate","FTPFolderDelete");
  msg = 'NoDisk';
 } else {
  var data = new Array("FolderSelect","FTPFolderCreate","FTPFolderModify","FTPFolderDelete");
 }

 for (i=0; i<data.length && data[i] != "" ; i++){
  if(msg.indexOf('NoDisk')!=-1){
   document.getElementById(data[i]).disabled=true;
   if(document.getElementById(data[i]).type=='button')
    CssBtnDisable(data[i]);
  } else {
   document.getElementById(data[i]).disabled=false;
   if(document.getElementById(data[i]).type=='button')
    CssBtnEnable(data[i]);
  }
 }
 getContent('','/cgi-bin/ftp.cgi?MaxClients',"function:showMaxClients");
}

function showMaxClients(msg){
 var msg = msg.split("\n");
 var MaxClients = window.document.getElementById('MaxClients');
 var MaxClientsPerHost = window.document.getElementById('MaxClientsPerHost');
 var MaxClientsData = new Array("10","15","25","50","75","100","150","200");
 var MaxClientsPerHostData = new Array("1","5","10","15","25","50","100");

 var MaxClientsDatastart = '<select id="MaxClientsSelect" style="font-family: Tahoma, Helvetica, Geneva, Arial, sans-serif;font-size: 11px;width:95%;margin-right: 10px;padding-top:2px;padding-left:5px;padding-bottom: 2px;padding-right:5px;">';
 var MaxClientsDataend = '</select>';

 for (i=0; i<MaxClientsData.length && MaxClientsData[i] != ""; i++){

  if(msg[0]==MaxClientsData[i])
   MaxClientsDataSelect = '<option value='+MaxClientsData[i]+' selected>'+MaxClientsData[i]+'</option>';
  else
   MaxClientsDataSelect = '<option value='+MaxClientsData[i]+'>'+MaxClientsData[i]+'</option>';

  MaxClientsDatastart += MaxClientsDataSelect;
 }
 MaxClientsDatastart += MaxClientsDataend;
 MaxClients.innerHTML = MaxClientsDatastart;

 var MaxClientsPerHostDatastart = '<select id="MaxClientsPerHostSelect" style="font-family: Tahoma, Helvetica, Geneva, Arial, sans-serif;font-size: 11px;width:95%;margin-right: 10px;padding-top:2px;padding-left:5px;padding-bottom: 2px;padding-right:5px;">';
 var MaxClientsPerHostDataend = '</select>';

 for (i=0; i<MaxClientsPerHostData.length && MaxClientsPerHostData[i] != ""; i++){

  if(msg[1]==MaxClientsPerHostData[i])
   MaxClientsPerHostDataSelect = '<option value='+MaxClientsPerHostData[i]+' selected>'+MaxClientsPerHostData[i]+'</option>';
  else
   MaxClientsPerHostDataSelect = '<option value='+MaxClientsPerHostData[i]+'>'+MaxClientsPerHostData[i]+'</option>';

  MaxClientsPerHostDatastart += MaxClientsPerHostDataSelect;
 }
 MaxClientsPerHostDatastart += MaxClientsPerHostDataend;
 MaxClientsPerHost.innerHTML = MaxClientsPerHostDatastart;

 hiddenBackgroundImage('wait_message');
}

function FTPSubmit(){
 var data = new Array("Port","PasvPort_1","PasvPort_2");
 var re=/[\S\w]+/;
 var num=/^\d+$/g;

 for (i=0; i<data.length && data[i] != "" ; i++){
  var object = document.getElementById(data[i]);
  var port = object.value;

  if(!re.test(port)){
   setTimeout(function(){object.focus();object.select();},10);
   alert('\''+port+'\' '+getWord("message_value_error"));
   return false;
  }

  if (! Check_num(data[i],port)){
   setTimeout(function(){object.focus();object.select();},10);
   alert('\''+port+'\' '+getWord("message_value_error"));
   return false;
  }

  if(data[i] != 'Port'){
   if (port <= 50000||port >= 65534){
    setTimeout(function(){object.focus();object.select();},10);
    alert('\''+port+'\' '+getWord("message_value_error"));
    return false;
   }
  } else {
   if (port <= 0||port >= 65534){
    setTimeout(function(){object.focus();object.select();},10);
    alert('\''+port+'\' '+getWord("message_value_error"));
    return false;
   }
  }
 }

 var ServerPort = document.getElementById('Port').value;
 var PasvPort_1 = document.getElementById('PasvPort_1').value;
 var PasvPort_2 = document.getElementById('PasvPort_2').value;

 if (PasvPort_2 <= PasvPort_1){
  alert('\''+PasvPort_1+'\' '+getWord("message_value_error"));
  setTimeout(function(){document.getElementById('PasvPort_1').focus();document.getElementById('PasvPort_1').select();},10);
  return false;
 }

 if (document.getElementById('status_enable').checked==true)
  var status='Enable';
 else
  var status='Disable';

 var MaxClients = document.getElementById("MaxClientsSelect").value;
 var MaxClientsPerHost = document.getElementById("MaxClientsPerHostSelect").value;

 showBackgroundImage('wait_message');
 getContent('','/cgi-bin/ftp.cgi?modify_ftp_conf&sysftp&'+status+'&'+PasvPort_1+'&'+PasvPort_2+'&'+ServerPort+'&'+MaxClients+'&'+MaxClientsPerHost,'function:showFTPMessage');
}

function AnonymousSubmit(){
 if (document.getElementById('Allow_Anon_Enable').checked==true)
  var Allow_Anon_Enable='YES';
 else
  var Allow_Anon_Enable='NO';

 if (document.getElementById('Anon_Access_ReadWrite').checked==true)
  var Anon_Access_ReadWrite='AllowAll';
 else
  var Anon_Access_ReadWrite='DenyAll';

 showBackgroundImage('wait_message');
 getContent('','/cgi-bin/ftp.cgi?modify_ftp_conf&anonyftp&'+Allow_Anon_Enable+'&'+Anon_Access_ReadWrite,'function:showFTPMessage');
}

function showFTPMessage(){
 hiddenBackgroundImage('wait_message');
 getFTPStatus();
}

function OnChgFTPStatus(id){
 if(id.indexOf('status_enable')!=-1){
  document.getElementById("status_enable").checked=true;
  document.getElementById("status_disable").checked=false;
 } else {
  document.getElementById("status_disable").checked=true;
  document.getElementById("status_enable").checked=false;
 }
}

function OnChgAccessType(id){
 if(id.indexOf('Anon_Access_ReadWrite')!=-1){
  document.getElementById("Anon_Access_ReadWrite").checked=true;
  document.getElementById("Anon_Access_Read").checked=false;
 } else {
  document.getElementById("Anon_Access_Read").checked=true;
  document.getElementById("Anon_Access_ReadWrite").checked=false;
 }
}

function OnChgAllowType(id){
 if(id.indexOf('Allow_Anon_Disable')!=-1){
  document.getElementById("Allow_Anon_Disable").checked=true;
  document.getElementById("Allow_Anon_Enable").checked=false;
 } else {
  document.getElementById("Allow_Anon_Enable").checked=true;
  document.getElementById("Allow_Anon_Disable").checked=false;
 }
}

function FTPFolderSelect(){
 var FolderName=document.getElementById("FolderSelect").value;
 //document.getElementById("FolderText").value=FolderName;
 window.document.getElementById('OLD_FOLDER').innerHTML = '<INPUT id=FolderName value=\"'+FolderName+'\" type=hidden>';
 FTPFolderUserData(FolderName);
}

function FTPFolderUserData(FolderName){
 var UsersData = document.getElementById("Users").value
 UsersData = UsersData.split("^");
 var FolderData = document.getElementById(FolderName).value;

 FolderData = FolderData.split("#");
 var DenyUser = FolderData[0].split(",");
 var AllowUser = FolderData[1].split(",");
 var data = new Array("Account","Login","Access");

 var table_height=28;
 var oTable=window.document.getElementById('UserData');
 var rowNum=oTable.rows.length;
 if(rowNum>1){
  rowNum = rowNum - 1;
  for(rIndex=0;rIndex<rowNum;rIndex++)
   oTable.deleteRow(-1);
 }

 for (i=0; i<UsersData.length && UsersData[i] != "" ; i++){
  var oTr=oTable.insertRow(-1);
  for (j=0; j<data.length && data[j] != "" ; j++){
   oCell=oTr.insertCell(j);
   oCell.style.cssText="text-align: center;";

   if(j==0){
    str = UsersData[i];
   }

   if(j==2){
    if(FolderData[1].indexOf('none')!=-1){
     FTPUserRadio(UsersData[i],FolderName,data[j],'YES');
    } else if((FolderData[1].indexOf(','+UsersData[i]+',')!=-1)||(FolderData[1].indexOf(UsersData[i]+',')!=-1)){
     FTPUserRadio(UsersData[i],FolderName,data[j],'NO');
    } else {
     FTPUserRadio(UsersData[i],FolderName,data[j],'YES');
    }
   }

   if(j==1){
    if(FolderData[0].indexOf(','+UsersData[i]+',')!=-1){
     FTPUserRadio(UsersData[i],FolderName,data[j],'YES');
    } else {
     FTPUserRadio(UsersData[i],FolderName,data[j],'NO');
    }
   }

   oCell.style.backgroundColor="#FFFFFF";
   oCell.innerHTML=str;

  }

  if(FolderData[0].indexOf(','+UsersData[i]+',')!=-1)
   continue;
  else
   document.getElementById(UsersData[i]+'^'+FolderName+'^Access').disabled=true;

 }

}

function FTPUserRadio(account,FolderName,data,datainner){
 if(datainner=="YES"){
  str = '<table cellspacing=2 cellpadding=3 border=0><tr><td><input type=radio id='+account+'^'+FolderName+'^'+data+' value='+datainner+' checked /></td><td>&nbsp;&nbsp;'+getWord("service_allow")+'</td><td><input type=radio id='+account+'^'+FolderName+'^'+data+' value='+datainner+' onClick=ChangeFTPStatus(this.id,this.value) /></td><td>&nbsp;&nbsp;'+getWord("service_disallow")+'</td></tr></table>';
 } else {
  str = '<table cellspacing=2 cellpadding=3 border=0><tr><td><input type=radio id='+account+'^'+FolderName+'^'+data+' value='+datainner+' onClick=ChangeFTPStatus(this.id,this.value) /></td><td>&nbsp;&nbsp;'+getWord("service_allow")+'</td><td><input type=radio id='+account+'^'+FolderName+'^'+data+' value='+datainner+' checked /></td><td>&nbsp;&nbsp;'+getWord("service_disallow")+'</td></tr></table>';
 }
 return str;
}

function ChangeFTPStatus(data,value){
 showBackgroundImage('wait_message');
 data = data.split("^");
 var id = data[0];
 var FolderName = data[1];
 var action = data[2];
 getContent('','/cgi-bin/ftp.cgi?ModifyFTPFolderAction&'+id+'&'+FolderName+'&'+action+'&'+value,'function:showFTPChangeStatus');
}

function showFTPChangeStatus(){
 location.replace ('ser_ftp.htm');
}

function OpneFTPFolderCreate(){
 window.document.getElementById('Action').innerHTML = '<INPUT id=FolderAction value=Create type=hidden>';
 window.document.getElementById('WindowTitle').innerHTML = getWord("service_samba_create_folder_title");
 setTimeout(function(){document.getElementById("FolderText").focus();document.getElementById("FolderText").select();},10);
 ShowCreatePopWindow('CreatepopContent');
}

function OpneFTPFolderModify(){
 window.document.getElementById('Action').innerHTML = '<INPUT id=FolderAction value=Modify type=hidden>';
 window.document.getElementById('WindowTitle').innerHTML = getWord("service_samba_modify_folder_title");
 var FolderName=document.getElementById("FolderSelect").value;

 if(FolderName==''){
  alert(getWord("message_select_folder"));
  return false;
 }

 if (! CheckShareSystemFolder(FolderName,'Modify')){
  alert(getWord("message_system_folder"));
  return false;
 }

 document.getElementById("FolderText").value = FolderName;
 setTimeout(function(){document.getElementById("FolderText").focus();document.getElementById("FolderText").select();},10);
 ShowCreatePopWindow('CreatepopContent');
}

function FTPFolderCreateCancel(){
 document.getElementById("FolderText").value = '';
 CloseCreatePopWindow('CreatepopContent');
}

function FTPFolderAction(){
 var Action = document.getElementById("FolderAction").value;
 if(Action=="Create")
  FTPFolderCreate();
 else
  FTPFolderModify();
}

function FTPFolderCreate(){
 var folder=document.getElementById("FolderSelect");
 var object = document.getElementById("FolderText");
 var folder_value=object.value;
 var HDDSTATUS=document.getElementById("HDDSTATUS").value;

 if(HDDSTATUS.indexOf("DISABLE") != -1){
  document.getElementById("FolderText").value='';
  return false;
 }

 if(folder_value==''){
  alert(getWord("message_fill_folder"));
  setTimeout(function(){object.focus();object.select();},10);
  return false;
 }

 if (! CheckShareSystemFolder(folder_value,'Create')){
  alert(getWord("message_already_folder")+'\n'+getWord("message_change_folder_name"));
  setTimeout(function(){object.focus();object.select();},10);
  return false;
 }

 if (! CheckShareUSBFolder(folder_value)){
  alert(getWord("message_already_folder")+'\n'+getWord("message_change_folder_name"));
  setTimeout(function(){object.focus();object.select();},10);
  return false;
 }

 if(FTPSelectIsExitItem(folder, folder_value, 'Create')){
  setTimeout(function(){object.focus();object.select();},10);
  alert(getWord("service_folder_exist"));
 } else {
  if (! FTPCheckFolderData(folder_value)){
   setTimeout(function(){object.focus();object.select();},10);
   alert(getWord("message_only_english"));
   return false;
  }
  showBackgroundImage('wait_message');
  FTPFolderCreateCancel();
  document.getElementById("FolderText").value='';
  getContent('','/cgi-bin/ftp.cgi?FolderCreate&'+folder_value,"function:showFTPChangeStatus");
 }
}

function FTPFolderModify(){
 var folder=document.getElementById("FolderSelect");
 var object = document.getElementById("FolderText");
 var folder_value=object.value;
 var select_index=folder.selectedIndex;
 var old_folder=document.getElementById("FolderName").value;
 var HDDSTATUS=document.getElementById("HDDSTATUS").value;

 if(HDDSTATUS.indexOf("DISABLE") != -1){
  document.getElementById("FolderText").value='';
  return false;
 }

 if(folder_value==''){
  alert(getWord("message_fill_folder"));
  setTimeout(function(){object.focus();object.select();},10);
  return false;
 }

 if (! CheckShareSystemFolder(folder_value,'Modify')){
  alert(getWord("message_already_folder")+'\n'+getWord("message_change_folder_name"));
  setTimeout(function(){object.focus();object.select();},10);
  return false;
 }

 if (! CheckShareUSBFolder(folder_value)){
  alert(getWord("message_already_folder")+'\n'+getWord("message_change_folder_name"));
  setTimeout(function(){object.focus();object.select();},10);
  return false;
 }

 if(FTPSelectIsExitItem(folder, folder_value, 'Modify')){
 	setTimeout(function(){object.focus();object.select();},10);
  alert(getWord("service_folder_exist"));
 } else {
  if (! FTPCheckFolderData(folder_value)){
   setTimeout(function(){object.focus();object.select();},10);
   alert(getWord("message_only_english"));
   return false;
  }
  showBackgroundImage('wait_message');
  FTPFolderCreateCancel();
  document.getElementById("FolderText").value='';
  getContent('','/cgi-bin/ftp.cgi?FolderModify&'+old_folder+'&'+folder_value,"function:showFTPChangeStatus");
 }
}

function FTPFolderDelete(){
 var folder=document.getElementById("FolderSelect");
 var folder_value=document.getElementById("FolderSelect").value;
 var select_index=folder.selectedIndex;
 var isDel=false;
 var HDDSTATUS=document.getElementById("HDDSTATUS").value;
 var object = document.getElementById('FolderText');

 if(HDDSTATUS.indexOf("DISABLE") != -1){
  document.getElementById("FolderText").value='';
  return false;
 }

 if(folder_value==''){
  alert(getWord("message_fill_folder"));
  return false;
 }

 if (! CheckShareSystemFolder(folder_value,'Modify')){
  alert(getWord("message_already_folder")+'\n'+getWord("message_change_folder_name"));
  return false;
 }

 if (! CheckShareUSBFolder(folder_value)){
  alert(getWord("message_already_folder")+'\n'+getWord("message_change_folder_name"));
  return false;
 }

 if(confirm(getWord("message_confirm"))){
  for (var i = 0; i < folder.options.length; i++){
   if (folder.options[i].value == folder_value){
    folder.remove(i);
    isDel=true;
    document.getElementById("FolderText").value='';
    getContent('','/cgi-bin/ftp.cgi?FolderDelete&'+folder_value,"function:showFTPChangeStatus");
    break;
   }
  }

  if(!isDel)
   alert(getWord("service_folder_not_exist"));
 }
}

function FTPCheckFolderData(value){
 var reg=/^[\w-.]+$/g
 var error = value.match(reg);
 if (error == null){
  return false;
 }
 return true;
}

function FTPSelectIsExitItem(objSelect, objItemValue, Action){
	var old_folder=document.getElementById("FolderName").value;
 var isExit = false;
 for (var i = 0; i < objSelect.options.length; i++){
  if(Action.indexOf('Create')!=-1){
   if (objSelect.options[i].value == objItemValue) {
    isExit = true;
    break;
   }
  } else if(Action.indexOf('Modify')!=-1){
   if ((objSelect.options[i].value == objItemValue)&&(old_folder!=objItemValue)) {
    isExit = true;
    break;
   }
  }
 }
 return isExit;
}

// ********************** FTP Function End ********************** //

// ********************** Share Folder Function Start ********************** //

function getSambaStatus(){
 showBackgroundImage('wait_message');
 getContent('','/cgi-bin/share.cgi?UsersData',"function:showUsersData");
}

function showUsersData(msg){
 msg = msg.split("\n");
 window.document.getElementById('UsersData').innerHTML = '<INPUT id=\"Users\" value=\"'+msg[0]+'\" type=hidden>';
 getContent('','/cgi-bin/share.cgi?SecurityData',"function:showSecurityData");
}

function showSecurityData(msg){
 msg = msg.split("\n");
 var str = '';
 for(i=0; i<msg.length && msg[i] != "" ; i++){
  var data = msg[i].split("^");
  str += '<INPUT id=\"'+data[0]+'\" value=\"'+data[1]+'\" type=hidden>';
 }
 window.document.getElementById('SecurityData').innerHTML = str;
 getContent('','/cgi-bin/share.cgi?USBData',"function:showUSBData");
}

function showUSBData(msg){
 msg = msg.split("\n");
 window.document.getElementById('USBData').innerHTML = '<INPUT id=\"USBFolderData\" value=\"'+msg[0]+'\" type=hidden>';
 getContent('','/cgi-bin/share.cgi?nas_state',"function:showSambaStatus");
}

function showSambaStatus(msg){
 msg = msg.split("\n");

 if(msg[0].indexOf("ON") != -1){
  document.getElementById("status_enable").checked=true;
  document.getElementById("status_disable").checked=false;
 } else {
  document.getElementById("status_enable").checked=false;
  document.getElementById("status_disable").checked=true;
 }

 if(msg[2].indexOf("Yes") != -1){
  document.getElementById("MBstatus_enable").checked=true;
  document.getElementById("MBstatus_disable").checked=false;
 } else {
  document.getElementById("MBstatus_enable").checked=false;
  document.getElementById("MBstatus_disable").checked=true;
 }

 if(msg[6].indexOf("Enable") != -1){
  document.getElementById("Oplocks_enable").checked=true;
  document.getElementById("Oplocks_disable").checked=false;
 } else {
  document.getElementById("Oplocks_enable").checked=false;
  document.getElementById("Oplocks_disable").checked=true;
 }

 if(msg[7].indexOf("Enable") != -1){
  document.getElementById("Archive_enable").checked=true;
  document.getElementById("Archive_disable").checked=false;
 } else {
  document.getElementById("Archive_enable").checked=false;
  document.getElementById("Archive_disable").checked=true;
 }

 window.document.getElementById('HDD_STATUS').innerHTML = '<INPUT id=HDDSTATUS value=\"'+msg[1]+'\" type=hidden>';
 window.document.getElementById('PublicQuota').value = msg[3];
 window.document.getElementById('SIZE').innerHTML = '<INPUT id=HDDSize value=\"'+msg[4]+'\" type=hidden>';

 if((msg[5]=='Unlimited')||(msg[5].indexOf("No public") != -1)){
  var str = '<font color=red>'+msg[5]+'</font>';
 } else if(msg[5]==0)
  var str = msg[5]+'MB';
 else
  var str = msg[5]+'B';

 window.document.getElementById('PublicQuotaUsed').innerHTML = str;

 if(msg[0].indexOf("ON") != -1)
  getContent('','/cgi-bin/share.cgi?FolderList',"function:showFolderList");
 else
  SmbFolderControl('NoDisk');
}

function showFolderList(msg){
 var FolderList = msg.split("\n");
 var opts = "<select size=\"7\" id=\"FolderSelect\" style=\"width: 200px;\" onChange=\"FolderSelect()\">";

 for(i=0; i<FolderList.length && FolderList[i] != "" ; i++){
  opts += "<option value='"+FolderList[i]+"'>"+FolderList[i]+"</option>";
 }
 opts+="</select>"
 document.getElementById("FolderList").innerHTML=opts;
 window.document.getElementById('OLD_FOLDER').innerHTML = '<INPUT id=FolderName value=\"\" type=hidden>';
 getContent('','/cgi-bin/share.cgi?DiskStatus',"function:SmbFolderControl");
}

function SmbFolderControl(msg){
 //var data = new Array("FolderSelect","FolderText","FolderCreate","FolderModify","FolderDelete");
 if(msg.indexOf('Extra')!=-1){
  var data = new Array("FolderCreate","FolderDelete");
  msg = 'NoDisk';
 } else {
  var data = new Array("FolderSelect","FolderCreate","FolderModify","FolderDelete");
 }

 for (i=0; i<data.length && data[i] != "" ; i++){
  if(msg.indexOf('NoDisk')!=-1){
   document.getElementById(data[i]).disabled=true;
   if(document.getElementById(data[i]).type=='button')
    CssBtnDisable(data[i]);
  } else {
   document.getElementById(data[i]).disabled=false;
   if(document.getElementById(data[i]).type=='button')
    CssBtnEnable(data[i]);
  }
 }
 hiddenBackgroundImage('wait_message');
}

function OnChgSMBStatus(id){
 if(id.indexOf('status_disable')!=-1){
  document.getElementById("status_disable").checked=true;
  document.getElementById("status_enable").checked=false;
 } else {
  document.getElementById("status_enable").checked=true;
  document.getElementById("status_disable").checked=false;
 }
}

function OnChgSMBMasterStatus(id){
 if(id.indexOf('MBstatus_disable')!=-1){
  document.getElementById("MBstatus_disable").checked=true;
  document.getElementById("MBstatus_enable").checked=false;
 } else {
  document.getElementById("MBstatus_enable").checked=true;
  document.getElementById("MBstatus_disable").checked=false;
 }
}

function OnChgSMBOplocksStatus(id){
 if(id.indexOf('Oplocks_disable')!=-1){
  document.getElementById("Oplocks_disable").checked=true;
  document.getElementById("Oplocks_enable").checked=false;
 } else {
  document.getElementById("Oplocks_enable").checked=true;
  document.getElementById("Oplocks_disable").checked=false;
 }
}

function OnChgSMBArchiveStatus(id){
 if(id.indexOf('Archive_disable')!=-1){
  document.getElementById("Archive_disable").checked=true;
  document.getElementById("Archive_enable").checked=false;
 } else {
  document.getElementById("Archive_enable").checked=true;
  document.getElementById("Archive_disable").checked=false;
 }
}

function Samba_submit(){
 var re=/[\S\w]+/;
 var HDDSize = document.getElementById("HDDSize").value;
 var object = document.getElementById("PublicQuota");
 var quota = object.value;


 if (document.getElementById('status_enable').checked==true)
  var status='start';
 else
  var status='stop';

 if (document.getElementById('MBstatus_enable').checked==true)
  var str='Yes';
 else
  var str='No';

 if (document.getElementById('Oplocks_enable').checked==true)
  var Oplocks='Enable';
 else
  var Oplocks='Disable';

 if (document.getElementById('Archive_enable').checked==true)
  var Archive='Enable';
 else
  var Archive='Disable';

 if (!re.test(quota)){
  setTimeout(function(){object.focus();object.select();},10);
  alert(getWord("message_cannot_empty"));
  return false;
 }

 if (! Check_num('PublicQuota',quota)){
  setTimeout(function(){object.focus();object.select();},10);
  alert('\''+quota+'\' '+getWord("message_value_error"));
  return false;
 }

 quota=parseInt(quota);
 HDDSize=parseInt(HDDSize);

 if(quota>=HDDSize){
  setTimeout(function(){object.focus();object.select();},10);
  alert(getWord("general_user_quota_size")+' \''+quota+'GB\' '+getWord("general_user_quota_gt")+' DISK \''+HDDSize+'GB\'');
  return false;
 }

 showBackgroundImage('wait_message');
 getContent('','/cgi-bin/share.cgi?ChgSMBStatus&'+status+'&'+str+'&'+quota+'&'+Oplocks+'&'+Archive,"function:showSMBMessage");
}

function showSMBMessage(){
 hiddenBackgroundImage('wait_message');
 getSambaStatus();
}

function FolderSelect(){
 var FolderName=document.getElementById("FolderSelect").value;
 //document.getElementById("FolderText").value=FolderName;
 window.document.getElementById('OLD_FOLDER').innerHTML = '<INPUT id=FolderName value=\"'+FolderName+'\" type=hidden>';
 FolderUserData(FolderName);
}

function FolderUserData(FolderName){
 var FolderData = document.getElementById(FolderName).value;
 var data = new Array("Account","Login","Access");

 if((FolderName.indexOf('Public')!=-1)||(FolderData.indexOf('anonymous')!=-1)){
  var table_height=28;
  var oTable=window.document.getElementById('UserData');

  var rowNum=oTable.rows.length;
  if(rowNum>1){
   rowNum = rowNum - 1;
   for(rIndex=0;rIndex<rowNum;rIndex++)
    oTable.deleteRow(-1);
  }

  var oTr=oTable.insertRow(-1);
  for (j=0; j<data.length && data[j] != "" ; j++){
   oCell=oTr.insertCell(j);
   oCell.style.cssText="text-align: center;";

   if(j==0)
    str = 'Anonymous';

   if((j==1)||(j==2))
    str = '<table cellspacing=2 cellpadding=3 border=0><tr><td><input type=radio id=\"Anonymous_'+data[j]+'_allow\" checked /></td><td>&nbsp;&nbsp;'+getWord("service_allow")+'</td><td><input type=radio id=\"Anonymous_'+data[j]+'_disallow\" /></td><td>&nbsp;&nbsp;'+getWord("service_disallow")+'</td></tr></table>';

   oCell.style.backgroundColor="#FFFFFF";
   oCell.innerHTML=str;
  }
  document.getElementById('Anonymous_Login_allow').disabled=true;
  document.getElementById('Anonymous_Login_disallow').disabled=true;
  document.getElementById('Anonymous_Access_allow').disabled=true;
  document.getElementById('Anonymous_Access_disallow').disabled=true;
 } else {
  ShowFolderUserData(FolderName);
 }
}

function ShowFolderUserData(FolderName){
 var UsersData = document.getElementById("Users").value
 UsersData = UsersData.split("^");
 var FolderData = document.getElementById(FolderName).value;
 FolderData = FolderData.split("#");
 var WriteList = FolderData[0].split(",");
 var InvalidUsers = FolderData[1].split(",");
 var data = new Array("Account","Login","Access");

 var table_height=28;
 var oTable=window.document.getElementById('UserData');
 var rowNum=oTable.rows.length;
 if(rowNum>1){
  rowNum = rowNum - 1;
  for(rIndex=0;rIndex<rowNum;rIndex++)
   oTable.deleteRow(-1);
 }

 for (i=0; i<UsersData.length && UsersData[i] != "" ; i++){
  var oTr=oTable.insertRow(-1);
  for (j=0; j<data.length && data[j] != "" ; j++){
   oCell=oTr.insertCell(j);
   oCell.style.cssText="text-align: center;";

   if(j==0){
    str = UsersData[i];
   }

   if(j==1){
    if(FolderData[1].indexOf('none')!=-1){
     UserRadio(UsersData[i],FolderName,data[j],'YES');
    } else if((FolderData[1].indexOf(','+UsersData[i]+',')!=-1)||(FolderData[1].indexOf(UsersData[i]+',')!=-1)){
     UserRadio(UsersData[i],FolderName,data[j],'NO');
    } else {
     UserRadio(UsersData[i],FolderName,data[j],'YES');
    }
   }

   if(j==2){
    if(FolderData[0].indexOf(','+UsersData[i]+',')!=-1){
     UserRadio(UsersData[i],FolderName,data[j],'YES');
    } else {
     UserRadio(UsersData[i],FolderName,data[j],'NO');
    }
   }

   oCell.style.backgroundColor="#FFFFFF";
   oCell.innerHTML=str;

  }

  if((FolderData[1].indexOf(','+UsersData[i]+',')!=-1)||(FolderData[1].indexOf(UsersData[i]+',')!=-1)){
   document.getElementById(UsersData[i]+'^'+FolderName+'^Access').disabled=true;
  }

 }

}

function UserRadio(account,FolderName,data,datainner){
 if(datainner=="YES"){
  str = '<table cellspacing=2 cellpadding=3 border=0><tr><td><input type=radio id='+account+'^'+FolderName+'^'+data+' value='+datainner+' checked /></td><td>&nbsp;&nbsp;'+getWord("service_allow")+'</td><td><input type=radio id='+account+'^'+FolderName+'^'+data+' value='+datainner+' onClick=ChangeStatus(this.id,this.value) /></td><td>&nbsp;&nbsp;'+getWord("service_disallow")+'</td></tr></table>';
 } else {
  str = '<table cellspacing=2 cellpadding=3 border=0><tr><td><input type=radio id='+account+'^'+FolderName+'^'+data+' value='+datainner+' onClick=ChangeStatus(this.id,this.value) /></td><td>&nbsp;&nbsp;'+getWord("service_allow")+'</td><td><input type=radio id='+account+'^'+FolderName+'^'+data+' value='+datainner+' checked /></td><td>&nbsp;&nbsp;'+getWord("service_disallow")+'</td></tr></table>';
 }
 return str;
}

function ChangeStatus(data,value){
 showBackgroundImage('wait_message');
 data = data.split("^");
 var id = data[0];
 var FolderName = data[1];
 var action = data[2];
 getContent('','/cgi-bin/share.cgi?ModifySMBFolderAction&'+id+'&'+FolderName+'&'+action+'&'+value,'function:showChangeStatus');
}

function showChangeStatus(){
 location.replace ('ser_share.htm');
}

function OpenFolderCreate(){
 window.document.getElementById('Action').innerHTML = '<INPUT id=FolderAction value=Create type=hidden>';
 window.document.getElementById('WindowTitle').innerHTML = getWord("service_samba_create_folder_title");
 setTimeout(function(){document.getElementById("FolderText").focus();document.getElementById("FolderText").select();},10);
 ShowCreatePopWindow('CreatepopContent');
}

function OpenFolderModify(){
 window.document.getElementById('Action').innerHTML = '<INPUT id=FolderAction value=Modify type=hidden>';
 window.document.getElementById('WindowTitle').innerHTML = getWord("service_samba_modify_folder_title");
 var folder_value=document.getElementById("FolderSelect").value;

 if(folder_value==''){
  alert(getWord("message_select_folder"));
  return false;
 }

 if(folder_value=='Public'){
  alert(getWord("message_system_folder"));
  return false;
 }

 showBackgroundImage('wait_message');
 getContent('','/cgi-bin/share.cgi?GetFolderStatus&'+folder_value,"function:showOpenFolderModify:"+folder_value);
}

function showOpenFolderModify(msg,FolderName){
 hiddenBackgroundImage('wait_message');
 document.getElementById("FolderText").value = FolderName;

 if(msg.indexOf('personal')!=-1){
  document.getElementById("personal").checked=true;
  document.getElementById("anonymous").checked=false;
 } else {
  document.getElementById("anonymous").checked=true;
  document.getElementById("personal").checked=false;
 }

 if((FolderName=='Disk_2')||(FolderName=='Disk_3')||(FolderName=='Media')||(FolderName=='fun_plug'))
  document.getElementById("FolderText").disabled = true;
 else {
  document.getElementById("FolderText").disabled = false;
  setTimeout(function(){document.getElementById("FolderText").focus();document.getElementById("FolderText").select();},10);
 }

 ShowCreatePopWindow('CreatepopContent');
}

function FolderCreateCancel(){
 document.getElementById("FolderText").value = '';
 document.getElementById("FolderText").disabled = false;
 document.getElementById("anonymous").checked=true;
 document.getElementById("personal").checked=false;
 CloseCreatePopWindow('CreatepopContent');
}

function FolderAction(){
 var Action = document.getElementById("FolderAction").value;
 if(Action=="Create")
  FolderCreate();
 else
  FolderModify();
}

function OnChgScurity(id){
 if(id.indexOf('personal')!=-1){
  document.getElementById("personal").checked=true;
  document.getElementById("anonymous").checked=false;
 } else {
  document.getElementById("anonymous").checked=true;
  document.getElementById("personal").checked=false;
 }
}

function FolderCreate(){
 var folder=document.getElementById("FolderSelect");
 var folder_value=document.getElementById("FolderText").value;
 var HDDSTATUS=document.getElementById("HDDSTATUS").value;
 var object = document.getElementById('FolderText');

 if(HDDSTATUS.indexOf("DISABLE") != -1){
  document.getElementById("FolderText").value='';
  return false;
 }

 if(folder_value==''){
  alert(getWord("message_fill_folder"));
  setTimeout(function(){object.focus();object.select();},10);
  return false;
 }

 if (! CheckShareSystemFolder(folder_value,'Create')){
  alert(getWord("message_already_folder")+'\n'+getWord("message_change_folder_name"));
  setTimeout(function(){object.focus();object.select();},10);
  return false;
 }

 if (! CheckShareUSBFolder(folder_value)){
  alert(getWord("message_already_folder")+'\n'+getWord("message_change_folder_name"));
  setTimeout(function(){object.focus();object.select();},10);
  return false;
 }

 if(SelectIsExitItem(folder, folder_value, 'Create')){
 	setTimeout(function(){object.focus();object.select();},10);
  alert(getWord("service_folder_exist"));
 } else {
  if (! CheckFolderData(folder_value)){
   setTimeout(function(){object.focus();object.select();},10);
   alert(getWord("message_only_english"));
   return false;
  }

  if(document.getElementById('anonymous').checked)
   FolderStatus = 'anonymous';
  else
  	FolderStatus = 'personal';

  showBackgroundImage('wait_message');
  FolderCreateCancel();
  document.getElementById("FolderText").value='';
  getContent('','/cgi-bin/share.cgi?FolderCreate&'+folder_value+'&'+FolderStatus,"function:showFolderMessage");
 }
}

function FolderModify(){
 var folder=document.getElementById("FolderSelect");
 var folder_value=document.getElementById("FolderText").value;
 var select_index=folder.selectedIndex;
 var old_folder=document.getElementById("FolderName").value;
 var HDDSTATUS=document.getElementById("HDDSTATUS").value;
 var object = document.getElementById('FolderText');

 if(HDDSTATUS.indexOf("DISABLE") != -1){
  document.getElementById("FolderText").value='';
  return false;
 }

 if(folder_value==''){
  alert(getWord("message_select_folder"));
  setTimeout(function(){object.focus();object.select();},10);
  return false;
 }

 if(folder_value!=old_folder){
  if (! CheckShareSystemFolder(folder_value,'Modify')){
   alert(getWord("message_already_folder")+'\n'+getWord("message_change_folder_name"));
   setTimeout(function(){object.focus();object.select();},10);
   return false;
  }

  if (! CheckShareUSBFolder(folder_value)){
  	alert(getWord("message_already_folder")+'\n'+getWord("message_change_folder_name"));
  	setTimeout(function(){object.focus();object.select();},10);
   return false;
  }
 }

 if(SelectIsExitItem(folder, folder_value, 'Modify')){
 	setTimeout(function(){object.focus();object.select();},10);
  alert(getWord("service_folder_exist"));
 } else {
  if (! CheckFolderData(folder_value)){
   setTimeout(function(){object.focus();object.select();},10);
   alert(getWord("message_only_english"));
   return false;
  }

  if(document.getElementById('anonymous').checked)
   FolderStatus = 'anonymous';
  else
  	FolderStatus = 'personal';

  showBackgroundImage('wait_message');
  FolderCreateCancel();
  document.getElementById("FolderText").value='';
  getContent('','/cgi-bin/share.cgi?FolderModify&'+old_folder+'&'+folder_value+'&'+FolderStatus,"function:showFolderMessage");
 }
}

function FolderDelete(){
 var folder=document.getElementById("FolderSelect");
 var folder_value=document.getElementById("FolderSelect").value;
 var select_index=folder.selectedIndex;
 var isDel=false;
 var HDDSTATUS=document.getElementById("HDDSTATUS").value;
 var object = document.getElementById('FolderText');

 if(HDDSTATUS.indexOf("DISABLE") != -1){
  document.getElementById("FolderText").value='';
  return false;
 }

 if(folder_value==''){
  alert(getWord("message_select_folder"));
  return false;
 }

 if (! CheckShareSystemFolder(folder_value,'Delete')){
  alert(getWord("message_system_folder"));
  return false;
 }

 if (! CheckShareUSBFolder(folder_value)){
  alert(getWord("message_system_folder"));
  return false;
 }

 if(confirm(getWord("message_confirm"))){
  for (var i = 0; i < folder.options.length; i++){
   if (folder.options[i].value == folder_value){
    folder.remove(i);
    isDel=true;
    document.getElementById("FolderText").value='';
    getContent('','/cgi-bin/share.cgi?FolderDelete&'+folder_value,"function:showFolderMessage");
    break;
   }
  }

  if(!isDel)
   alert(getWord("service_folder_not_exist"));
 }

}

function showFolderMessage(){
 //getSambaStatus();
 location.replace ('ser_share.htm');
}

function CheckFolderData(value){
 var reg=/^[\w-.]+$/g
 var error = value.match(reg);
 if (error == null){
  return false;
 }
 return true;
}

function SelectIsExitItem(objSelect, objItemValue, Action){
	var old_folder=document.getElementById("FolderName").value;
 var isExit = false;
 for (var i = 0; i < objSelect.options.length; i++){
  if(Action.indexOf('Create')!=-1){
   if (objSelect.options[i].value == objItemValue) {
    isExit = true;
    break;
   }
  } else if(Action.indexOf('Modify')!=-1){
   if ((objSelect.options[i].value == objItemValue)&&(old_folder!=objItemValue)) {
    isExit = true;
    break;
   }
  }
 }
 return isExit;
}

// ********************** Share Folder Function End ********************** //

// ********************** NFS Function Start ********************** //

function getNFSStatus(){
 showBackgroundImage('wait_message');
 getContent('','/cgi-bin/nfs.cgi?getNFSStatus',"function:showgetNFSStatus");
}

function showgetNFSStatus(msg){
 msg = msg.split("\n");
 if(msg[0].indexOf("ON") != -1){
  document.getElementById("status_enable").checked=true;
  document.getElementById("status_disable").checked=false;
 } else {
  document.getElementById("status_enable").checked=false;
  document.getElementById("status_disable").checked=true;
 }

 getContent('','/cgi-bin/nfs.cgi?DiskStatus',"function:NFSActionControl");
}

function NFSActionControl(msg){
 var data = new Array("status_enable","status_disable","NFSChangeBtn");
 for (i=0; i<data.length && data[i] != "" ; i++){
  if(msg.indexOf('NoDisk')!=-1){
   document.getElementById(data[i]).disabled=true;
   if(document.getElementById(data[i]).type=='button')
    CssBtnDisable(data[i]);
  } else {
   document.getElementById(data[i]).disabled=false;
   if(document.getElementById(data[i]).type=='button')
    CssBtnEnable(data[i]);
  }
 }

 if(msg.indexOf('NoDisk')!=-1)
  hiddenBackgroundImage('wait_message');
 else
  getContent('','/cgi-bin/nfs.cgi?NFSFolder',"function:ShowNFSFolder");
}

function ShowNFSFolder(msg){
 path = msg.split("\n");
 window.document.getElementById('share_folder').innerHTML = '<b>'+path[0]+'</b>';
 window.document.getElementById('now_share_folder').innerHTML = '<INPUT id=\"NowShareFolder\" value=\"'+path[0]+'\" type=hidden />';
 hiddenBackgroundImage('wait_message');

 if(path[0].indexOf("None")!=-1){
  gopath('/home');
 } else {
  gopath(path[1]);
 }
}

function gopath(path){
 var str="";
 //var path_length=path.length;
 //var now_path = path.substr(5,4096);
 //if(path_length<=8)
  //str='/';

 var now_path = path.substr(0,4096);
 window.document.getElementById('now_path').innerHTML = '<b>&nbsp;'+str+now_path+'</b><INPUT id=now_path_value value=\"'+str+now_path+'\" type=hidden>';
 getContent('DirList','/cgi-bin/nfsDir.cgi?'+path);
}

function OnChgNFSStatus(id){
 var path = document.getElementById('NowShareFolder').value;
 if(id.indexOf('status_enable')!=-1){
  if(path.indexOf("None")!=-1){
   document.getElementById("status_disable").checked=true;
   document.getElementById("status_enable").checked=false;
   alert(getWord("message_nfs_share_folder_msg"));
  } else {
   document.getElementById("status_enable").checked=true;
   document.getElementById("status_disable").checked=false;
  }
 } else {
  document.getElementById("status_disable").checked=true;
  document.getElementById("status_enable").checked=false;
 }
}

function NFSChange() {
 if (document.getElementById('status_enable').checked==true)
  var status='Enable';
 else
  var status='Disable';

 showBackgroundImage('wait_message');
 getContent('','/cgi-bin/nfs.cgi?NFSChange&'+status,"function:showNFSChange");
}

function selectNFSDir(id,value){
 var old_Select = "";
 var num = document.getElementById('num_value').value;

 for (x=0; x<num; x++){
  if(("subDir_"+x)!=(id)){
   if (document.getElementById("subDir_"+x).checked==true){
    document.getElementById("subDir_"+x).checked=false;
    old_Select = "subDir_"+x;
   }
  }
 }

 //var multi=/^[\w\s-\/.]+$/g
 var multi=/^[\w\s-\/.\[\]{}()`~!@$%\'+,;=]+$/
 if (!multi.test(value)){
  alert(getWord("message_only_english"));
  document.getElementById(id).checked=false;

  if(old_Select != "")
   document.getElementById(old_Select).checked=true;

  return false;
 }

 if(confirm(getWord("message_confirm"))){
  showBackgroundImage('ShowiTune');
  getContent('','/cgi-bin/nfs.cgi?nfs_dir&'+value,"function:showNFSChange");
 } else {
  if(old_Select != ""){
   document.getElementById(old_Select).checked=true;
   document.getElementById(id).checked=false;
  } else {
   document.getElementById(id).checked=false;
  }
 }

}

function showNFSChange(){
 hiddenBackgroundImage('wait_message');
 location.replace ('ser_nfs.htm');
}

// ********************** NFS Function End ********************** //

// ********************** USER Function Start ********************** //

function UserData(){
 showBackgroundImage('wait_message');
 getContent('','/cgi-bin/user.cgi?AllUsersData',"function:showAllUsersData");
}

function showAllUsersData(msg){
 msg = msg.split("\n");
 window.document.getElementById('UsersData').innerHTML = '<input type=hidden id=UsersDataList value=\"' + msg[0] + '\" />';
 getContent('','/cgi-bin/user.cgi?HDDSize',"function:showHDDSizeMessage");
}

function showHDDSizeMessage(msg){
 window.document.getElementById('SIZE').innerHTML = '<INPUT id=HDDSize value=\"'+msg+'\" type=hidden>';
 getContent('','/cgi-bin/user.cgi?user_data_list',"function:showUserDataMessage");
}

function showUserDataMessage(msg){
 UserDataList = msg.split("\n");
 for (i=0; i<UserDataList.length && UserDataList[i] != "" ; i++){
  var UserData = UserDataList[i].split("\^");

  var table_height=28;
  var data = new Array("Account","Login","Access","delete","size");
  var oTable=window.document.getElementById('UserData');
  var oTr=oTable.insertRow(-1);

  for (j=0; j<UserData.length && UserData[j] != "" ; j++){

   oCell=oTr.insertCell(j);
   oCell.style.cssText="text-align: left;padding: 0px 0px 0px 10px;";

   if(j==0){
   	oCell.style.cssText="text-align: center;";
    str='<input type=checkbox id=User_'+i+' value=\"'+UserData[1]+'\" />';
   }

   if(j==1){
    oCell.style.cssText="padding: 0px 0px 0px 10px;color: #0000FF;";
    str='<a style=\"color: #008800;background-color: #FFFFFF;\" id='+UserData[0]+' href=javascript:ShowModifyPopWindow(\"'+UserData[1]+'\")>'+UserData[j];
   }

   if(j==2){
    oCell.style.cssText="padding: 0px 0px 0px 10px;";
    if(UserData[j].indexOf("none") != -1){
     str='Unlimited';
	 str = "<font color=red>"+str+"</font>";
    } else {
     str=UserData[j];
     if(str=="0"){
      str='Unlimited';
	  str = "<font color=red>"+str+"</font>";
     } else
      str = str + "B";
    }
   }

   if(j==3){
    oCell.style.cssText="padding: 0px 0px 0px 10px;";
    if(UserData[j].indexOf("none") != -1){
     str='Unlimited';
	 str = '<font color=red>'+str+'</font>';
    } else {
     if(UserData[j]=='0')
      str = UserData[j]+'MB';
     else
      str = UserData[j]+'B';
    }
   }

   oCell.style.backgroundColor="#FFFFFF";
   oCell.innerHTML=str;
  }
 }
 window.document.getElementById('Value').innerHTML = '<INPUT id=Now_Value value=\"'+i+'\" type=hidden>';
 hiddenBackgroundImage('wait_message');
 //getContent('','/cgi-bin/user.cgi?HDDUseFree',"function:showHDDUseFreeMessage");
}

function showHDDUseFreeMessage(msg){
 if(msg!=''){
  HDDUseFree = msg.split("\n");
  var p = new pie();
  p.add(getWord("status_usb_used"),HDDUseFree[0]);
  p.add(getWord("status_usb_available"),HDDUseFree[1]);
  p.render("pieCanvas", "Pie Graph")
 }
 hiddenBackgroundImage('wait_message');
}

function SelectUserAll(){
 var num = document.getElementById('Now_Value').value;
 var checked=document.getElementById("UserAll").checked;
 for (x=0; x<num; x++){
  document.getElementById("User_"+x).checked=checked;
 }
}

function User(id){
 var re=/[\S\w]+/;
 var HDDSize = document.getElementById("HDDSize").value;
 var data = new Array(id+'Name',id+'Passwd',id+'Quota');
 var name = document.getElementById(id+"Name").value;
 var passwd = document.getElementById(id+"Passwd").value;
 var quota = document.getElementById(id+"Quota").value;

 for (i=0; i<data.length && data[i] != "" ; i++){
  object = document.getElementById(data[i]);
  value = object.value;
  str = data[i];

  if((data[i]=="ModifyPasswd")||(data[i]=="CreateQuota")||(data[i]=="ModifyQuota")){
   if(quota=='')
    quota=0;

   if(passwd=='')
    passwd='none';
  } else {
   if (!re.test(value)){
    setTimeout(function(){object.focus();object.select();},10);

    if(data[i]=='CreateName'){
     alert(getWord("message_invalid_id"));
    } else if(data[i]=='CreatePasswd'){
     alert(getWord("message_invalid_passwd"));
    }

    return false;
   }
   if (! Check_Data(value)){
    setTimeout(function(){object.focus();object.select();},10);
    alert(getWord("message_only_english"));
    return false;
   }
   if (! CheckStartChar(value)){
    setTimeout(function(){object.focus();object.select();},10);
    alert(getWord("message_only_english_start"));
    return false;
   }
  }

  if ((data[i]=="CreateQuota")||(data[i]=="ModifyQuota")){
   if (! Check_num(data[i],quota)){
   	setTimeout(function(){object.focus();object.select();},10);
    alert('\''+quota+'\' '+getWord("message_value_error"));
    return false;
   }
   quota=parseInt(quota);
   HDDSize=parseInt(HDDSize);

   if(quota>=HDDSize){
   	setTimeout(function(){object.focus();object.select();},10);
   	alert(getWord("general_user_quota_size")+' \''+quota+'GB\' '+getWord("general_user_quota_gt")+' Drive 1 \''+HDDSize+'GB\'');
    return false;
   }
  }

  if (data[i]=="CreateName"){
   if(value.length < 3){
   	setTimeout(function(){object.focus();object.select();},10);
    alert(getWord("message_input_account"));
    return false;
   }
   if (! Check_system(value)){
    setTimeout(function(){object.focus();object.select();},10);
    alert(getWord("message_invalid_id"));
    return false;
   }
  if (! Check_Same(value)){
   	setTimeout(function(){object.focus();object.select();},10);
    alert(getWord("message_same_id"));
    return false;
   }
  }
 }

 CloseCreatePopWindow(id+'popContent');
 showBackgroundImage('wait_message');
 if (id=="Create"){
  getContent('','/cgi-bin/user.cgi?adduser&'+name+'&'+passwd+'&'+quota,'function:ModifyOK');
 } else {
 	getContent('','/cgi-bin/user.cgi?modifyuser&'+name+'&'+passwd+'&'+quota,'function:ModifyOK');
 }
}

function DeleteUser(){
 var num = document.getElementById('Now_Value').value;
 var str = '';
 for (x=0; x<num; x++){
  if (document.getElementById("User_"+x).checked==true)
   var VALUE = document.getElementById("User_"+x).value+'^';
  else
   continue;

   str += VALUE;
 }
 if(str!=''){
  showBackgroundImage('wait_message');
  if(confirm(getWord("message_confirm")))
   getContent('','/cgi-bin/user.cgi?deluser&'+str,'function:ModifyOK');
  else
   hiddenBackgroundImage('wait_message');
 }
}

function CancelPopWindow(id){
 var data = new Array('CreateName','CreatePasswd','ModifyName','ModifyPasswd');
 for (i=0; i<data.length && data[i] != "" ; i++){
  document.getElementById(data[i]).value = '';
 }
 document.getElementById('CreateQuota').value = '5';
 document.getElementById('ModifyQuota').value = '5';
 CloseCreatePopWindow(id);
}

function ModifyOK(msg){
  hiddenBackgroundImage('wait_message');
  location.replace ('gen_user.htm');
}

// ********************** USER Function End ********************** //

// ********************** DISK Function Start ******************** //
function Disk_Check(){
  showBackgroundImage('wait_message'); 
 getContent('','/cgi-bin/setup.cgi?CheckDevice','function:DiskUI_Status');
}

function DiskUI_Status(msg){
 msg = msg.split("\n");
 var TmpMsg = '';
 var limit="0:5"
 if((TmpMsg=="start")&&(msg[0]=="stop"))
  formatOK();
  if(msg[0]=="start"){
   TmpMsg = msg[0];
   showBackgroundImage('wait_message');
   setTimeout("Disk_Check()",5000)
  } else {
 showBackgroundImage('wait_message');
 getContent('','/cgi-bin/setup.cgi?RAIDSTATUS','function:RAIDSTATUS');
 }
}

function RAIDSTATUS(msg){
 msg = msg.split("\n");
 if((msg[0].indexOf('SingleDisk')!=-1)||(msg[0].indexOf('NoDisk')!=-1)){
  document.getElementById("linear").disabled=true;
  document.getElementById("raid0").disabled=true;
  document.getElementById("raid1").disabled=true;
  document.getElementById("FormatButton").disabled=true;
  CssBtnDisable('FormatButton');
 } else if(msg[0].indexOf('linear')!=-1){
  document.getElementById("linear").checked=true;
  document.getElementById("raid0").checked=false;
  document.getElementById("raid1").checked=false;
 } else if(msg[0].indexOf('raid0')!=-1){
  document.getElementById("linear").checked=false;
  document.getElementById("raid0").checked=true;
  document.getElementById("raid1").checked=false;
 } else if(msg[0].indexOf('raid1')!=-1){
  document.getElementById("linear").checked=false;
  document.getElementById("raid0").checked=false;
  document.getElementById("raid1").checked=true;
 } else {
  document.getElementById("linear").checked=false;
  document.getElementById("raid0").checked=false;
  document.getElementById("raid1").checked=false;
 }

 if(msg[0].indexOf('NoDisk')!=-1){
  document.getElementById("RepairButton").disabled=true;
  CssBtnDisable('RepairButton');
  document.getElementById("DeleteButton").disabled=true;
  CssBtnDisable('DeleteButton');
  document.getElementById("SmartAction").disabled=true;
  CssBtnDisable('SmartAction');
  document.getElementById("Smartenable").disabled=true;
  document.getElementById("Smartdisable").disabled=true;
 }

 window.document.getElementById('raid_mode').innerHTML = '<INPUT id=Old_raid_mode value=\"'+msg[0]+'\" type=hidden>';

 if(msg[1].indexOf('rebuild')!=-1){
  rebuild_info = msg[2].split("^");
  if(rebuild_info[1].indexOf('sda')!=-1)
   str = 'Drive 1 --> Drive 2';
  else
   str = 'Drive 2 --> Drive 1';

  window.document.getElementById('BigSmall').innerHTML = '<INPUT id=DisksStatus value=\"'+rebuild_info[0]+'\" type=hidden>';
  window.document.getElementById("RebuildData").innerHTML = str;
  var RaidStatus = msg[3];
 } else {
  window.document.getElementById("RebuildData").innerHTML = "&nbsp;";
  document.getElementById("RebuidAction").disabled = true;
  CssBtnDisable('RebuidAction');
  var RaidStatus = msg[2];
 }

 if(RaidStatus.indexOf('Yes')!=-1){
  window.document.getElementById('RaidLevel').innerHTML = getWord("tools_hdd_logical_raid");
  getContent('','/cgi-bin/setup.cgi?Logical_Volumes','function:Logical_Volumes');
 } else {
  window.document.getElementById('RaidLevel').innerHTML = getWord("tools_hdd_single_mode");
  getContent('','/cgi-bin/setup.cgi?SingleDisk_Volumes','function:SingleDisk_Volumes');
 }

}

function Logical_Volumes(Logical){
 Logical = Logical.split("\n");
 if(Logical[0].indexOf('appear')!=-1){
  Logical[0]="--"; Logical[1]="--"; Logical[2]="--"; Logical[3]="Fail";
 }

 var table_height=28;
 var oTable=window.document.getElementById('LogicalDiskData');
 var oTr=oTable.insertRow(-1);
 oTr=oTable.insertRow(-1);
 for (i=0; i<Logical.length && Logical[i] != "" ; i++){

  oCell=oTr.insertCell(i);
  oCell.style.cssText="text-align: center;";

  if(i==3){
   if((Logical[i].indexOf('Fail')!=-1)||(Logical[i].indexOf('recovery')!=-1)){
    oCell.style.cssText="text-align: center;color: #E24242;";
    //str = '<font color=red>'+str+'</font>';
   }
  }

  str = Logical[i];
  oCell.style.backgroundColor="#FFFFFF";
  oCell.innerHTML=str;
 }
 getContent('','/cgi-bin/setup.cgi?Extra_Disks','function:Extra_Disks');
}

function SingleDisk_Volumes(msg){
 msg = msg.split("\n");
 var Old_raid_mode = window.document.getElementById('Old_raid_mode').value;
 var table_height=28;
 var oTable=window.document.getElementById('LogicalDiskData');
 var oTr=oTable.insertRow(-1);
 oTr=oTable.insertRow(-1);
 for (i=0; i<msg.length && msg[i] != "" ; i++){

  oTr=oTable.insertRow(-1);
  Data = msg[i].split(":");
  for (s=0; s<Data.length && Data[s] != "" ; s++){

   oCell=oTr.insertCell(s);
   oCell.style.cssText="text-align: center;";
   str = Data[s];

   if((s==1)||(s==2)){
    if(str.indexOf('--')!=-1)
     oCell.style.cssText="text-align: center;";
   }

   if(s==3){
    if(str.indexOf('format')!=-1){
     if(Old_raid_mode.indexOf('SingleDisk')!=-1){
      DiskID='sda';
      str = '<input class=BtnSubmit3 type=button id=\"'+DiskID+'_'+i+'\" value=\"'+getWord("button_format")+'\" onclick=\"SingleFormat(this.id)\" />';
     } else if(Old_raid_mode.indexOf('DaulDisk')!=-1){
      if(i==0)
       DiskID='sda';
      else
       DiskID='sdb';
      str = '<input class=BtnSubmit3 type=button id=\"'+DiskID+'_'+i+'\" value=\"'+getWord("button_format")+'\" onclick=\"SingleFormat(this.id)\" />';
     }
    } else if(str.indexOf('No Disk')!=-1){
    	str = '<font color=red>'+str+'</font>';
     //oCell.style.cssText="text-align: center;color: #E24242;";
    }
   }

   oCell.style.backgroundColor="#FFFFFF";
   oCell.innerHTML=str;
  }
 }
 getContent('','/cgi-bin/setup.cgi?Extra_Disks','function:Extra_Disks');
}

function Extra_Disks(msg){
 msg = msg.split(":");
 var table_height=28;
 var oTable=window.document.getElementById('LogicalDiskData');
 var oTr=oTable.insertRow(-1);
 oTr=oTable.insertRow(-1);
 for (i=0; i<msg.length && msg[i] != "" ; i++){

  oCell=oTr.insertCell(i);
  oCell.style.cssText="text-align: center;";

  str = msg[i];
  oCell.style.backgroundColor="#FFFFFF";
  oCell.innerHTML=str;
 }

 getContent('','/cgi-bin/setup.cgi?Physical_Disks','function:Physical_Disks');
}

function Physical_Disks(msg){
 Physical = msg.split("\n");
 var Old_raid_mode = window.document.getElementById('Old_raid_mode').value;
 var table_height=28;
 var oTable=window.document.getElementById('PhysicalDiskData');
 var oTr=oTable.insertRow(-1);
 oTr=oTable.insertRow(-1);
 for (k=0; k<Physical.length && Physical[k] != "" ; k++){

  oTr=oTable.insertRow(-1);
  Data = Physical[k].split(":");
  for (s=0; s<Data.length && Data[s] != "" ; s++){

   oCell=oTr.insertCell(s);
   oCell.style.cssText="text-align: center;";
   str = Data[s];

   if(s==0){
    if(str.indexOf('SCSI0')!=-1)
     str="Drive 1"

    if(str.indexOf('SCSI1')!=-1)
     str="Drive 2"
   }

   if(s==3){
    if(str.indexOf('Ready')!=-1){
     str = '<font color=green>'+str+'</font>';
    } else if((str=='No Disk')||(str.indexOf('FAIL')!=-1)){
	 str = '<font color=red>'+str+'</font>';
    }
   }

   if(s==4){
    if((str.indexOf('removed')!=-1)||(str.indexOf('rebuilding')!=-1)||(str.indexOf('Disabled')!=-1)){
     //oCell.style.cssText="text-align: center;color: #E24242;";
     str = '<font color=red>'+str+'</font>';
    }
   }

   oCell.style.backgroundColor="#FFFFFF";
   oCell.innerHTML=str;
  }
 }
 window.document.getElementById("Disk").innerHTML = '<INPUT id=\"DiskData\" value=\"'+msg+'\" type=hidden>';
 getContent('','/cgi-bin/setup.cgi?USB_Disks','function:USB_Disks');
}

function USB_Disks(USB){
 USB = USB.split("\n");
 for (i=0; i<USB.length && USB[i] != "" ; i++){
  getContent('','/cgi-bin/setup.cgi?USB_Disks_Data&'+USB[i],'function:USB_Disks_Data');
 }

 var Old_raid_mode = document.getElementById("Old_raid_mode").value;
 if(Old_raid_mode=='NoDisk'){
  document.getElementById("Smartenable").checked=false;
  document.getElementById("Smartdisable").checked=false;
 }
 getContent('','/cgi-bin/setup.cgi?SmartStatus','function:ShowSmartStatus');
}

function USB_Disks_Data(USBDiskData){
 USBDiskData = USBDiskData.split("\n");

 var table_height=28;
 var oTable=window.document.getElementById('USBDiskData');
 var oTr=oTable.insertRow(-1);
 oTr=oTable.insertRow(-1);
 for (j=0; j<USBDiskData.length && USBDiskData[j] != "" ; j++){

  oCell=oTr.insertCell(j);
  oCell.style.cssText="text-align: center;";

  str = USBDiskData[j];
  oCell.style.backgroundColor="#FFFFFF";
  oCell.innerHTML=str;
 }
}

function ShowSmartStatus(msg){
 if(msg.indexOf('NoDisk')!=-1){
  document.getElementById("Smartenable").disabled=true;
  document.getElementById("Smartdisable").disabled=true;
  document.getElementById("SmartAction").disabled=true;
  CssBtnDisable('SmartAction');
 } else if(msg.indexOf('Enabled')!=-1){
  document.getElementById("Smartenable").checked=true;
  document.getElementById("Smartdisable").checked=false;
 } else {
  document.getElementById("Smartenable").checked=false;
  document.getElementById("Smartdisable").checked=true;
 }
 getContent('','/cgi-bin/setup.cgi?SpinDownStatus','function:ShowSpinDownStatus');
}

function ShowSpinDownStatus(msg){
 msg = msg.split("\n");
 if(msg[0].indexOf('NoDisk')!=-1){
  document.getElementById("Spindownenable").disabled=true;
  document.getElementById("Spindowndisable").disabled=true;
  document.getElementById("ChgSpindownSetting").disabled=true;
  CssBtnDisable('ChgSpindownSetting');
 } else if(msg[0].indexOf('Enable')!=-1){
  document.getElementById("Spindownenable").checked=true;
  document.getElementById("Spindowndisable").checked=false;
 } else {
  document.getElementById("Spindownenable").checked=false;
  document.getElementById("Spindowndisable").checked=true;
 }

 var data = new Array("10","20","30","60","120");
 var value = '';
 var SipnDownTime = window.document.getElementById('SipnDownTime');
 start = '<select id="TimeSelect">';
 end = '</select>';
 for (i=0; i<data.length && data[i] != "" ; i++){

  switch (data[i]) {
   case (data[i] = "10"): value = '120'; break;
   case (data[i] = "20"): value = '240'; break;
   case (data[i] = "30"): value = '241'; break;
   case (data[i] = "60"): value = '242'; break;
   case (data[i] = "120"): value = '244'; break;
  }

  if (value==msg[1])
   select = '<option value='+value+' selected>'+data[i]+'</option>';
  else
   select = '<option value='+value+'>'+data[i]+'</option>';

  start += select;
 }
 start += end;
 start += '&nbsp;&nbsp;'+getWord("message_idletime_unit");
 SipnDownTime.innerHTML = start;

 hiddenBackgroundImage('wait_message');
}

function OnChgRAIDStatus(id){
 if(id.indexOf('linear')!=-1){
  document.getElementById("linear").checked=true;
  document.getElementById("raid0").checked=false;
  document.getElementById("raid1").checked=false;
 } else if(id.indexOf('raid0')!=-1){
  document.getElementById("linear").checked=false;
  document.getElementById("raid0").checked=true;
  document.getElementById("raid1").checked=false;
 } else if(id.indexOf('raid1')!=-1){
  document.getElementById("linear").checked=false;
  document.getElementById("raid0").checked=false;
  document.getElementById("raid1").checked=true;
 } else {
  document.getElementById("linear").checked=false;
  document.getElementById("raid0").checked=false;
  document.getElementById("raid1").checked=false;
 }
}

function OnChgSmartStatus(id){
 if(id.indexOf('Smartenable')!=-1){
  document.getElementById("Smartenable").checked=true;
  document.getElementById("Smartdisable").checked=false;
 } else {
  document.getElementById("Smartenable").checked=false;
  document.getElementById("Smartdisable").checked=true;
 }
}

function OnChgSpindownStatus(id){
 if(id.indexOf('Spindownenable')!=-1){
  document.getElementById("Spindownenable").checked=true;
  document.getElementById("Spindowndisable").checked=false;
 } else {
  document.getElementById("Spindownenable").checked=false;
  document.getElementById("Spindowndisable").checked=true;
 }
}

function Rebuid_action(){
 var rebuild_info = document.getElementById("DisksStatus").value;
 if(rebuild_info.indexOf('small')!=-1){
  alert(getWord("tools_hdd_rebuild_error_msg"));
 } else {
  if (confirm('Rebuild RAID1 ???')){
   showBackgroundImage('wait_message');
   getContent('','/cgi-bin/setup.cgi?Security','function:StartRebuildDisk');
  }
 }
}

function StartRebuildDisk(){
 getContent('','/cgi-bin/setup.cgi?raid1_rebuild','function:REBUILDSTATUS');
}

function REBUILDSTATUS(){
 hiddenBackgroundImage('wait_message');
}

function CreateRaid(){
 if (document.getElementById('linear').checked==true)
  var newMode='linear';
 else if (document.getElementById('raid0').checked==true)
  var newMode='raid0';
 else if (document.getElementById('raid1').checked==true)
  var newMode='raid1';
 else
  var newMode='empty';

 format_action(newMode);
}

function format_action(newMode){
 if(newMode.indexOf('empty')!=-1){
  alert(getWord("tools_hdd_format_alert"));
  return;
 }

 if(newMode.indexOf('linear')!=-1)
  var str = 'JBOD';
 else
  var str = newMode;
 
 var status=RAID_Status();
 if(status=="0"){
  var sure = confirm(getWord("button_create")+' '+getWord("tools_hdd_fun_raidfun")+' '+str+' ?');
  if(sure){
   showBackgroundImage('wait_message');
   getContent('','/cgi-bin/setup.cgi?Security','function:StartRaidFormat:'+newMode);
  } else {
   var Old_raid_mode = document.getElementById("Old_raid_mode").value;
   OnChgRAIDStatus(Old_raid_mode);
  }
 }
}

function StartRaidFormat(msg,newMode){
 getContent('','/cgi-bin/setup.cgi?format_hdd&'+newMode,'function:formatOK');
}

function SingleFormat(DiskID){
 var sure = confirm(getWord("tools_hdd_format_msg"));
 if(sure){
  showBackgroundImage('wait_message');
  getContent('','/cgi-bin/setup.cgi?Security','function:StartSingleFormat:'+DiskID);
 } else
  return;
}

function StartSingleFormat(msg,DiskID){
 getContent('','/cgi-bin/setup.cgi?SingleFormat&'+DiskID,'function:formatOK');
}

function SmartAction(){
 if (document.getElementById('Smartenable').checked==true)
  var newMode='Enable';
 else
  var newMode='Disable';

 getContent('','/cgi-bin/setup.cgi?SmartAction&'+newMode,'function:refresh');
}

function ChgSpindownSetting(){
 if (document.getElementById('Spindownenable').checked==true)
  var newMode='Enable';
 else
  var newMode='Disable';

var  TimeSelect = document.getElementById('TimeSelect').value
 getContent('','/cgi-bin/setup.cgi?SpinDownAction&'+newMode+'&'+TimeSelect,'function:refresh');
}

function formatOK(msg){
 hiddenBackgroundImage('wait_message');
 alert(getWord("tools_hdd_format_finish"));
 location.replace ('tool_disk.htm');
 //location.replace ('tool_reboot.htm');
}

function delete_action(){
 var status=RAID_Status();
 if(status=="0"){
  if (confirm(getWord("tools_hdd_delete_msg_up")+'\n'+getWord("tools_hdd_delete_msg_down")+'\n'+getWord("message_confirm"))){
   showBackgroundImage('wait_message');
   getContent('','/cgi-bin/setup.cgi?Security','function:StartDeleteDisk');
  }
 }
}

function StartDeleteDisk(){
 getContent('','/cgi-bin/setup.cgi?deletedisk_hdd','function:refresh');
}

function scandisk_action(){
 var status=RAID_Status();
 if(status=="0"){
  if (confirm(getWord("tools_hdd_repair_msg"))){
   showBackgroundImage('wait_message');
   getContent('','/cgi-bin/setup.cgi?Security','function:StartScanDisk');
  }
 }
}

function StartScanDisk(){
 getContent('','/cgi-bin/setup.cgi?scandisk_hdd','function:scandiskOK');
}

function scandiskOK(msg){
 hiddenBackgroundImage('wait_message');
 alert(getWord("tools_hdd_repair_ok"));
}

function refresh(){
 location.replace ('tool_disk.htm');
}

function RAID_Status(){
 var raid_status  = getContent('','/cgi-bin/setup.cgi?CheckDevice','return',false);
 raid_status = raid_status.split("\n");
 if(raid_status[0]=="start"){
  alert(getWord("tools_hdd_raid_wait_msg"));
  location.replace ('tool_disk.htm');
 }else
  return 0;
}

// ********************** DISK Function End ********************** //

// ********************** LOG Function Start ********************* //

function SyslogKernel(file){
 showBackgroundImage('wait_message');
 getContent('','/cgi-bin/log.cgi?syslog&'+file,'function:SyslogKernelShow:'+file);
}

function SyslogKernelShow(msg,file){
 var opts = '<textarea cols=100 rows=20 id='+file+' />'
 opts += msg;
 opts += "</textarea>"

 document.getElementById("Message").innerHTML=opts;
 document.getElementById("File").innerHTML='<INPUT id=FileName value=\"'+file+'\" type=hidden>';;
 hiddenBackgroundImage('wait_message');
}

function LogRefresh(){
 var FileName = document.getElementById('FileName').value;
 SyslogKernel(FileName);
}

function LogClean(){
	showBackgroundImage('wait_message');
 var FileName = document.getElementById('FileName').value;
 getContent('','/cgi-bin/log.cgi?LogClean&'+FileName,'function:LogRefresh');
}

function ClipperBoard(){
 id = document.getElementById("FileName").value;
 document.getElementById(id).select();
 var
 hv = document.getElementById(id).createTextRange();
 hv.execCommand("Copy");
}
// ********************** LOG Function End *********************** //

// ********************** Check Data Function Start ************************ //

function AdminPassword(value){
 var re=/[\S\w]+/;

 if(value.length < 3){
  len="short";
  return false;
 }
 if (!re.test(value)){
 	len="ok";
  return false;
 }
 if (! Check_Data(value)){
 	len="ok";
  return false;
 }
 return true;
}

function Check_Data(value){
 var reg=/^[\w-.]+$/g
 var error = value.match(reg);
 if (error == null){
  return false;
 }
 return true;
}

function CheckStartChar(value){
 var reg_start = /^[\w]/
 var error_start = value.match(reg_start);
 if (error_start == null){
  return false;
 }
 return true;
}

function Check_system(value){
 var system = new Array("root","toor","bin","daemon","sys","sync","shutdown","halt","ftp","nobody","admin");
 for (s=0; s<system.length && system[s] != "" ; s++){
  if (system[s] == value){
   return false;
  }
 }
 return true;
}

function Check_Same(value){
 userDataList = document.getElementById('UsersDataList').value;
 userDataList = userDataList.split("^");
 for (j=0; j<userDataList.length && userDataList[j] != "" ; j++){
  if (userDataList[j] == value){
   return false;
  }
 }
 return true;
}

function Check_num(id,num){
 var reg = /^(\d+)$/;
 if (!reg.test(num)){
  return false;
 }
 return true;
}

function CheckShareSystemFolder(folder_value, Action){
 var HDDFolder = new Array("Public","Media","BitTorrent","Disk_2","Disk_3","fun_plug");
 var old_folder=document.getElementById("FolderName").value;

 if(Action.indexOf('Modify')!=-1){
  for (i=0; i<HDDFolder.length && HDDFolder[i] != "" ; i++){
   if(HDDFolder[i]==old_folder)
    return false;
  }
 }

 for (i=0; i<HDDFolder.length && HDDFolder[i] != "" ; i++){
  if(HDDFolder[i]==folder_value)
   return false;
 }
 return true;
}

function CheckShareUSBFolder(folder_value){
 var USBFolder = document.getElementById("USBFolderData").value;
 USBFolder = USBFolder.split("^");
 for (i=0; i<USBFolder.length && USBFolder[i] != "" ; i++){
  if(USBFolder[i].indexOf(folder_value)!=-1)
   return false;
 }
 return true;
}

function CheckSystemFolder(folder_value){
 var HDDFolder = new Array("Public","Media","BitTorrent","Disk_2");
 for (i=0; i<HDDFolder.length && HDDFolder[i] != "" ; i++){
  if(HDDFolder[i].indexOf(folder_value)!=-1)
   return false;
 }

 var USBFolder = document.getElementById("USBFolderData").value;
 USBFolder = USBFolder.split("^");
 for (i=0; i<USBFolder.length && USBFolder[i] != "" ; i++){
  if(USBFolder[i].indexOf(folder_value)!=-1)
   return false;
 }
 return true;
}

// ********************** Check Data Function End ************************** //
