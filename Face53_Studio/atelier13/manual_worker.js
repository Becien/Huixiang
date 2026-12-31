/* One open transport per origin; duplicate tabs don't exhaust the browser's HTTP slots. */
const ports=new Set();let stream=null;
onconnect=e=>{
  const port=e.ports[0];port.onmessage=({data})=>{
    if(data==='join'){
      ports.add(port);
      if(!stream)stream=new EventSource('/tab'+location.search);
    }else if(data==='leave'){
      ports.delete(port);port.close();
      if(!ports.size){stream?.close();stream=null;}
    }
  };
};
