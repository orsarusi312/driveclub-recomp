# SPDX-License-Identifier: GPL-2.0-or-later
"""Read-only subset of the legacy Havok binary tag format at EVOS +24.

Format reference: Physis src/havok/binary_tag_file_reader.rs (Inseok Lee,
MIT). Version 4 cross-checks: MeitouClient docs/formats/havok-tagfile.md
and py-creation-lib native/havok/src/hkx/tagfile2014.rs. No native object construction. Unsupported versions/fields return
bounded progress metadata; only a completed walk can report reference paths.
"""
from collections import Counter, defaultdict, deque
from bisect import bisect_left
import re

from track_import import require

MAGIC = bytes.fromhex('1e0db0cacefa11d0')
SIZES = {1:1,3:4,4:16,5:32,6:48,7:64}


class Tags:
    def __init__(self, data, hits, observe=None):
        self.observe = observe
        self.data = data
        self.pos = 24
        self.hits = sorted(hits)
        self.strings = ['',None]
        self.sdk = None
        self.subparts = []
        self.types = [('object',[])]
        self.fields = {}
        self.objects = ['null']
        self.links = defaultdict(set)
        self.arrays = []
        self.budget = 4000000
        self.schema = []
        self.version = None
        self.last = None
        self.last_layout = None
        self.integers = []

    def take(self,n):
        p = self.pos
        require(0<=n<=len(self.data)-p,'truncated field')
        self.pos += n
        return self.data[p:self.pos]

    def number(self):
        value = 0
        for shift in range(0,70,7):
            b = self.take(1)[0]
            require(shift!=63 or b<2,'oversized integer')
            value |= (b&127)<<shift
            if b<128:
                return -(value>>1) if value&1 else value>>1
        raise ValueError('oversized integer')

    def count(self,limit):
        n = self.number()
        require(0<=n<=limit,'count out of range')
        return n

    def string(self,identifier=True):
        n = self.number()
        if n<=0:
            require(-n<len(self.strings),'invalid string reference')
            value = self.strings[-n]
        else:
            require(n<=8192 and len(self.strings)<65536,'string limit')
            value = self.take(n).decode('utf8','replace')
            self.strings.append(value)
        if identifier:
            require(value is not None and re.fullmatch(r'[A-Za-z_0-9:<> ,.*-]{0,128}',value),'unexpected identifier')
        return value

    def schema_type(self):
        name = self.string()
        version = self.number()
        parent = self.count(len(self.types)-1)
        fields = list(self.types[parent][1])
        own = []
        for _ in range(self.count(256)):
            key = self.string()
            code = self.count(63)
            width = self.count(4096) if code&32 else 1
            target = (self.string(False) or '') if code&15 in (8,9) else ''
            require(len(target)<=128 and width>0,'invalid type or tuple')
            own.append((key,code,width,target))
        require(len(self.types)<1024 and len(fields)+len(own)<=512,'type budget')
        fields.extend(own)
        self.types.append((name,fields))
        self.fields[name] = fields
        self.schema.append(dict(name=name,version=version,parent=self.types[parent][0],members=own))

    def record(self, fields, count, column, depth):
        require(depth<=16,'nested structure limit')
        mask = int.from_bytes(self.take((len(fields)+7)//8),'little')
        for i,(key,code,width,target) in enumerate(fields):
            if not mask>>i&1:
                continue
            self.last = key
            if code&16:
                for _ in range(count):
                    self.values(key,code&15,target,self.count(2000000)*width,True,depth)
            elif code&32:
                for _ in range(count):
                    self.values(key,code&15,target,width,True,depth)
            else:
                self.values(key,code&15,target,count,column,depth)

    def values(self,key,kind,target,count,array,depth):
        start = self.pos
        self.last_layout = dict(offset=start,kind=kind,count=count,array=array,depth=depth)
        self.budget -= count+1
        require(self.budget>=0,'value budget')
        obj = len(self.objects)-1
        details = {}
        sample = []
        if kind==0:
            return
        if kind in SIZES:
            size = SIZES[kind]
            if array and kind==4:
                components = self.number()
                self.last_layout['components'] = components
                require(1<=components<=4,'invalid vector component count')
                size = 4*components
                details['components'] = components
                start = self.pos
            raw = self.take(count*size)
            if kind==1:
                sample = list(raw[:8])
        elif kind==2:
            if array:
                width = self.number()
                self.last_layout['integer_width'] = width
                require(width in (4,8),'invalid integer storage width')
                details['integer_width'] = width
                start = self.pos
            for i in range(count):
                value = self.number()
                if i<8:
                    sample.append(value)
            if count>=12 and len(self.integers)<512:
                self.integers.append((start,count,key))
        elif kind==8:
            for _ in range(count):
                ref = self.count(65535)
                if ref:
                    self.links[obj].add((key,ref))
        elif kind==9:
            require(target in self.fields,'missing struct schema')
            self.record(self.fields[target],count,array,depth+1)
            return
        elif kind==10:
            for i in range(count):
                value = self.string(False)
                if self.observe and key=='name' and i==0 and value:
                    sample.append(value[:128])
        else:
            raise ValueError('unsupported member type')
        if self.observe:
            self.observe(obj,key,kind,count,start,self.pos,sample)
        if (sample and len(self.subparts)<128 and
                re.search('numVert|numTri|stride|material|subpart|indexType|shapeKey',key,re.I)):
            self.subparts.append(dict(object=obj,member=key,count=count,first=sample))
        if array and count>=3:
            n = bisect_left(self.hits,self.pos)-bisect_left(self.hits,start)
            if n or count>=32 or re.search('index|indices|material|subpart',key,re.I):
                require(len(self.arrays)<16384,'array budget')
                self.arrays.append(dict(object=obj,member=key,kind=kind,count=count,
                                        start=start,end=self.pos,coordinate_starts=n,depth=depth,**details))

    def paths(self):
        paths = []
        require(all(ref<len(self.objects) for refs in self.links.values() for _,ref in refs),
                'unresolved object reference')
        todo = deque([(i,[]) for i,t in enumerate(self.objects) if t=='hkpPhysicsData'])
        seen = set()
        while todo and len(paths)<24:
            i,path = todo.popleft()
            if i in seen or len(path)>=12:
                continue
            seen.add(i)
            if 'ExtendedMeshShape' in self.objects[i]:
                paths.append(path)
            for key,j in sorted(self.links[i]):
                if j not in seen:
                    todo.append((j,path+[[i,self.objects[i],key,j,self.objects[j]]]))
        return paths

    def parse(self):
        report = dict(complete=False,runtime_registration_verified=False)
        try:
            require(self.take(8)==MAGIC and self.number()==1,'legacy file-info missing')
            self.version = self.number()
            require(self.version in (3,4),'unsupported tag version')
            if self.version==4:
                self.sdk = self.string()
                require(self.sdk and self.sdk.startswith('hk_'),'invalid SDK identifier')
            for _ in range(65536):
                tag = self.number()
                if tag==2:
                    self.schema_type()
                elif tag==4:
                    name,fields = self.types[self.count(len(self.types)-1)]
                    require(name!='object','null class')
                    self.objects.append(name)
                    self.record(fields,1,False,0)
                elif tag==7:
                    report.update(physics_to_mesh_paths=self.paths(),complete=True,
                                  trailing_bytes=len(self.data)-self.pos)
                    break
                else:
                    raise ValueError('unsupported tag '+str(tag))
            else:
                raise ValueError('tag budget')
        except ValueError as exc:
            report.update(stop=str(exc),last_layout=self.last_layout,last_class=self.schema[-1]['name'] if self.schema else None,
                          object_type=self.objects[-1],class_count=len(self.schema))
        interesting = re.compile('Mesh|Shape|Material|Physics|RigidBody|Collid|Surface|Storage|Triangle',re.I)
        report.update(version=self.version,sdk=self.sdk,subpart_fields=self.subparts,offset=self.pos,last_member=self.last,
                      classes=[s for s in self.schema if interesting.search(s['name'])][:64],
                      object_counts=Counter(self.objects[1:]).most_common(64),
                      arrays=sorted(self.arrays,key=lambda a:(-a['coordinate_starts'],-a['count']))[:64])
        # Name array owners and link paths only after validating all references.
        if report['complete']:
            report['physics_path_count_capped'] = len(report['physics_to_mesh_paths'])==24
            for field in report['arrays']:
                field['owner'] = self.objects[field['object']]
            report['mesh_links'] = [[i,self.objects[i],key,j,self.objects[j]]
                for i in sorted(self.links) for key,j in sorted(self.links[i])
                if interesting.search(self.objects[j])][:128]
        return report
