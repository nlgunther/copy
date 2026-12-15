#!/usr/bin/env python
# coding: utf-8

# # Design

# Rename existing files in target
# 
# Save renamed files to archive subdirectory
# 
# Find common files, and unique files (copy the latter simply)
# 
# For each pair of common files:
# 1. Make dictionaries of two files
# 1. Find common keys and unique keys
# 1. Update with unique keys
# 1. For common keys, 
#     1. 
# 

#    # Set Copy Direction 

# In[24]:


FROM_USB = True#False
WINDOWS = True
SAVE_LEGACY = False


# # Intro - Imports

# In[25]:


import os,sys,re,shutil,win32api,yaml
get_ipython().run_line_magic('pwd', '')


# In[26]:


get_ipython().run_line_magic('pwd', '')


# In[27]:


from personal.nlgcode.general_code.find_all_drives import find_dir as fad


# In[28]:


with open('copy_config.yml') as f:
    config = yaml.safe_load(f)
gdrive = config['gdrive']
found_gdrive = True
gdrive


# In[29]:


drives = win32api.GetLogicalDriveStrings()
drives = drives.split(r'\000')[:-1]
print(drives)
dirdict = {}
for d in drives:
    for k in 'PortFiles,My Drive'.split(','):
        path = os.path.join(d,k)
        if os.path.isdir(path):
            dirdict[k] = path
            continue
print('Drive dictionary from GetLogicalDriveStrings() %s' % dirdict)

if not found_gdrive:
    if 'My Drive' in dirdict:
        gdrive = dirdict['My Drive']
        print('Found %s via LogicalDriveString' % gdrive)
        FoundGDrive = True


# In[30]:


sys.path.append(os.path.join(gdrive,'PyLibNLG'))
import similarity as sim
import proc_docs as proc, nlgutls as ngutls
datetime,reduce,reload,lm,lf = [getattr(ngutls,k) for k in 'datetime,reduce,reload,lm,lf'.split(',')]


# In[31]:


from odf.opendocument import OpenDocumentText

from odf.style import (Style, TextProperties, ParagraphProperties, ListLevelProperties, TabStop, TabStops)

from odf.text import (H, P, List, ListItem, ListStyle, ListLevelStyleNumber, ListLevelStyleBullet)

from odf import teletype

reload(proc)

reload(sim)


def compare_ds(olddict,badkeys,newdict):
    for k in badkeys:
        print(k,d[k],newdict[k])

def hindex(s):
    m = proc.hashlib.sha256()
    m.update(s.encode())
    return m.hexdigest()

convert_tkn = lambda text: re.sub(r'\s+',' ',re.sub(r'^\s*<.{1,20}>|[^\w ]',' ',str(text).strip().lower())).strip()

convert = lambda text: re.sub(r'\W','',str(text).strip()).lower()

convert_tkn = lambda text: re.sub(r'\s+',' ',re.sub(r'^\s*<.{1,20}>|[^\w ]',' ',str(text).strip().lower())).strip()

fsim = lambda row: sim.similarity(*row) # given a list of two lists of tokens, separate the lists and apply sim
fsim_list = lambda row: fsim(lm(lambda s: s.split(),row)) # given a list of stories, split each and apply fsim

get_commonkeys = lambda srcdict,tgtdict: list(set(srcdict.keys()) & set(tgtdict.keys()))

def combine_files_(fn,paths):
    return combine_file_dicts(*[proc.get_dict_from_file(os.path.join(path,fn)) for path in paths])
def order_stories(d):
    return [(k,d[k]) for k in sorted(list(d.keys()),reverse=True)]

############# TESTING ##############

def compare(k,*ds): # test a key
    ar = []
    wordgroups = [set(combine_list([convert(proc.re.split(r'\W',story)) for story in d[k]])) for d in ds]
    basewords = wordgroups[0]
    for i,words in enumerate(wordgroups[1:]):
        if words - basewords: ar.append((k,i,words - basewords))
    return ar # list of dictionary indices in ds[1:]

today = proc.datetime.datetime.today().date()
# compar = [compare(k,srcdict,tgtdict) for k in commonkeys] # test all keys
# [e for e in compar if e]


# ## Get paths to two directories and find common file names

# ## Find UBS and Local PortFiles and Set Directories

# In[32]:


WINDOWS


# In[33]:


docdir = '.'
portlocal,portstr  = fad(docdir,'PortFiles')
print(portstr)


# In[34]:


if WINDOWS:
    #FOR WINDOWS ... FOR Unix see below
    import win32api
    ds = win32api.GetLogicalDriveStrings().split("\x00")

    usbdrives = [d for d in ds if d and os.path.isdir(os.path.join(d,'PortFiles'))]
    print(usbdrives)
#     assert len(usbdrives)==1, 'There are more than one usbdrives: %s has length %i' %(str(usbdrives),len(usbdrives))
    portfiles = usbdrives[0]
    print('Found USB with PortFiles: %s' % portfiles)
else:
    # FOR UNIX ... use windows api for windows
    # FIND PortFiles

    prex = 'PortFiles'

    topportfilesive = '/run/media'

    portfiles,portfilesstr = find_dir(topportfilesive,prex)
    print(portfilesstr)


# In[35]:


massfiles = os.path.join(*'NLGFiles NLGMassFiles'.split())
paths_ = [[portfiles]*3,
#          [r'C:/Users/nlgun/Documents'] + [r'C:/Users/nlgun']*2]
         [os.path.dirname(docdir)]*3]

# OPTIONAL!!!!
if not FROM_USB: paths_.reverse()

drs_ = 'PortFiles Downloads .ipynb_checkpoints'.split()

print(paths_,drs_)

drss = [[os.path.join(path,dr) for path,dr in zip(paths,drs_)] for paths in paths_]
for drs in drss:
    drs.insert(0,os.path.join(drs[0],massfiles))
drss = [[os.path.normpath(path) for path in drs] for drs in drss]
drss[0].append(r'.ipynb_checkpoints')
drss


# ## Copy Unique SourceFiles from NLGMassFiles

# ### Set up nlgmassfile_paths

# In[36]:


nlgmassfile_paths = [drs[0] for drs in drss]
print('SOURCE FILES are %s; TARGET FILES are %s' % tuple(ngutls.lm(str,nlgmassfile_paths)))


# In[37]:


os.path.isdir('/run/media/nlgunther/PortFiles/PortFiles/NLGFiles/NLGMassFiles'),os.path.isdir(((nlgmassfile_paths[0])))


# In[38]:


test_is_dir = lambda path: os.path.isdir(path)

def testpath(path, test = test_is_dir):
    assert test(path), 'Path %s failed test' % path

testpaths = lambda paths, test= test_is_dir: [testpath(path,test) for path in paths]

print('/run/media/nlgunther/PortFiles/PortFiles/NLGFiles/NLGMassFiles')
testpaths(nlgmassfile_paths)

print('ALL paths %s are valid directories' % str(nlgmassfile_paths))


# ### Get ODT files only from nlgmassfile_paths 

# In[39]:


NUM2PRINT = 5
filenames = [ngutls.lf(lambda p: os.path.splitext(p)[-1]=='.odt'
                # IGNORE files that are dated or are labeled as copies
                # COMMENT this out to see all unique odt files
                and not re.search(r'(?i)\d{3}\d+|copy',p)
                       ,os.listdir(path))
             for path in nlgmassfile_paths]
sourceset,targetset = ngutls.lm(set,filenames)


# ### GET commonfilenames in nlgmassfile_paths

# In[40]:


commonfilenames = list(sourceset & targetset)
uniquesourcefilenames = list(sourceset - targetset)
for name,filesets in zip('common unique_source'.split(),(commonfilenames,uniquesourcefilenames)):
    print(('PARTIAL LIST of %i ' % NUM2PRINT) + name.upper() + ' files',filesets[:NUM2PRINT])


# In[41]:


# paths = list(reversed(paths))
# print(nlgmassfile_paths)
# sourcefiles,targetfiles = [os.listdir(dr) for dr in nlgmassfile_paths]
# print(set(sourcefiles) - set(targetfiles))
# uniquesourcefiles = list(set(sourcefiles) - set(targetfiles))


# ### Copy the Unique Source Files Target

# In[42]:


nlgmassfile_paths


# In[43]:


if uniquesourcefilenames:
    print("Copying %i unique source files" % len(uniquesourcefilenames))
    uniquepathpairs_ = [[os.path.join(path,fn) for fn in uniquesourcefilenames] for path in nlgmassfile_paths] # first path, then files
    uniquepathpairs = list(zip(*uniquepathpairs_)) # zip source file (exists), target file (doesn't exist)
    print(uniquepathpairs[:5],len(uniquepathpairs))
#     allpathpairs = uniquepathpairs[0] + uniquepathpairs[1]
    #     assert testnlgmassfile_paths(uniquepathpairs_[0], lambda x: os.path.isfile(x))
    for sourcepath,targetpath in uniquepathpairs:
        shutil.copy2(sourcepath,targetpath)
else: print('No unique source files to copy')


# # Function

# ## Combine file dictionaries from NLGMassFiles

# In[44]:


testsim= lambda row: sim.similarity(*lm(lambda s: s.split(),row))

def combine_file_dicts(srcdict,tgtdict):
    # get common keys from the two dictionaries
    commonkeys = get_commonkeys(srcdict,tgtdict)
    re = proc.re
    hashlib = proc.hashlib
    import numpy as np
    import itertools as itls
    sim_thresh = 0.95
    i,changedks = 0,[]
    for k in commonkeys:
        # get the story lists for key (date) k
        srcstories,tgtstories = [d[k] for d in (srcdict,tgtdict)]
        # convert the stories for each list to eliminate uniformative characters 
        # and make a list of hash indices for source and target lists
        srchash,tgthash = [ngutls.lm(lambda s: hindex(convert(s)),stories) for stories in (srcstories,tgtstories)]
        # make a dictionary mapping the target hashes to the stories
        tgthashdict = dict(zip(tgthash,tgtstories))
        # find the new hashes and the the associated new stories
        newstoriesset = set(tgthash) - set(srchash)
        newstories = [tgthashdict[h] for h in list(newstoriesset)]
        if newstories:print(k,newstories) # DEBUG
        # because different hashes may result from minor changes, perform a cosine similarity analysis
        if newstories:
            # tokenize each story in source and target story lists, leaving the white space in place
            # but converting long white space to a single space
            rows,cols = [np.array(lm(convert_tkn,strs)) for strs in (srcstories,newstories)]
            # create a #|source stories| by #|target stories| 2D array for testing all pairs' similarity
            m, n = [len(x) for x in (rows,cols)]
            testar = np.array(list(itls.product(rows,cols))).reshape(m,n,2)
            simar = np.apply_along_axis(fsim_list,-1,testar) # fsim_list splits on white space and tests pairs
            newar = np.apply_along_axis(all,0,(simar<sim_thresh))
            print('newar',newar)
            if newar.any():
                tested_newstories = np.array(newstories)[newar].tolist()
                print('adding',tested_newstories)
                srcstories.extend(tested_newstories)
                srcdict[k]=srcstories
                changedks.append(k)
    for k in tgtdict.keys(): # add the tgtdict k,v pairs where k is new to srcdict
        if k not in commonkeys: srcdict[k] = tgtdict[k]
    return srcdict


# In[45]:


# A Test
print(nlgmassfile_paths)
d = combine_file_dicts(*[proc.get_dict_from_file(os.path.join(path,'info.odt')) for path in nlgmassfile_paths])


# In[46]:


get_ipython().run_line_magic('pwd', '')


# In[47]:


nlgmassfile_paths
len(d)


# # Apply to all common files

# ##  Loop through commonfilenames from nlgmassfile_paths

# In[48]:


# paths.reverse()
def combine_files_(fn,paths = nlgmassfile_paths):
    return combine_file_dicts(*[proc.get_dict_from_file(os.path.join(path,fn)) for path in paths])

combined_files,problems = [],[]
for fn in commonfilenames:
    try: combined_files.append((fn,combine_files_(fn)))

    except:
        problems.append(fn)
#         continue


# In[49]:


problems


# In[50]:


combdict = dict(combined_files)
k = sorted(combdict.keys())[0]
# k,combdict[k]


# In[51]:


commonfilenames


# # Convert Existing Common Files in Target

# In[52]:


if SAVE_LEGACY:
    today,nlgmassfile_paths[1]

    legacyfilename = 'legacy'
    legacypath = os.path.join(nlgmassfile_paths[1],legacyfilename)
    print(legacypath)
    if not os.path.isdir(legacypath):
        print('made %s directory at %s' % (legacyfilename,legacypath))
        os.mkdir(legacypath)

    commonfilenames[:10]


# ## Save Legacy Files, Creating Legacy Subdirectory if Needed

# In[53]:


if SAVE_LEGACY:
    ar=[]
    print(nlgmassfile_paths)

    targetpath = nlgmassfile_paths[1]
    print('The target path for new legacy files is %s' % legacypath)
    assert os.path.split(legacypath)[0] == targetpath
    for fn in commonfilenames:
        newfn = '%s_%s%s' % (os.path.splitext(fn)[0],str(today).replace('-','_'),os.path.splitext(fn)[-1])
    #     newfn = '%s%s' % (os.path.splitext(fn)[0],'.txt')
        try:os.rename(os.path.join(targetpath,fn),os.path.join(legacypath,newfn) )
        except (FileExistsError,FileNotFoundError) as e:
            tpl = (fn,newfn,e)
            print(*tpl)
            ar.append((tpl))
            continue
    #     break

    ar, nlgmassfile_paths[0]


# ### Correct Mistakes if Needed

# In[54]:


if SAVE_LEGACY:
    targetpath = paths[1]

    get_ipython().run_line_magic('cd', '$targetpath')
    get_ipython().run_line_magic('cd', 'legacy')
    get_ipython().run_line_magic('pwd', '')

    # ONE-OFF ERROR CORRECTION - FILES MOVED TO LEGACY BEFORE COMBINED FILES CREATED
    legacypath = '.'
    CORRECT = True#False
    if CORRECT:
        print(legacypath)
        rex = r'_2021_10_\d+'
        sourcetargetpaths = [(os.path.join(legacypath,fn), os.path.join(paths[1],re.sub(rex,'',fn)))
                       for fn in os.listdir(legacypath) if os.path.isfile(os.path.join(legacypath,fn))
                       and not os.path.isfile(os.path.join(paths[1],re.sub(rex,'',fn)))]
        print(sourcetargetpaths[:3])
    #                   and re.search(rex,fn)]
    #     for sourcepath,targetpath in sourcetargetpaths:
    #         shutil.copy2(sourcepath,targetpath)
        #     break


# In[ ]:





# In[55]:


# ONE-OFF ERROR CORRECTION
CORRECT = False

if SAVE_LEGACY and CORRECT:
    print(legacypath)
    rex = r'_2021_10_\d+'
    targetpaths = [os.path.join(paths[0],fn) 
                   for fn in os.listdir(paths[0]) if os.path.isfile(os.path.join(paths[0],fn))
                  and re.search(rex,fn)]
    for path in targetpaths:
        shutil.move(path,os.path.join(legacypath,os.path.basename(path)))
    #     break


# # Write Combined Files

# ## Imports

# In[56]:


from odf.opendocument import OpenDocumentText

from odf.style import (Style, TextProperties, ParagraphProperties, ListLevelProperties, TabStop, TabStops)

from odf.text import (H, P, List, ListItem, ListStyle, ListLevelStyleNumber, ListLevelStyleBullet)

from odf import teletype


# ## Process all Common Files 

# In[57]:


nlgmassfile_paths[1]


# In[58]:


# make sure you define combdict first!
def save_odf(fn):
    d = combdict[fn]
    ar=[]
    for k,v in sorted(d.items(),reverse=True):
        lines = [proc.re.sub(r'\n+',r'\n',l.encode().decode().strip()) for l in v if l.strip()]
        # changed to have separate paragraphs for each line, so can re-parse next time 
        ar.extend(['<%i/%i/%i>' % (k.month,k.day,k.year) + l for l in lines])#''.join(lines))
    testdoc = OpenDocumentText()
    for e in ar:
        p = P()
        teletype.addTextToElement(p,e)
        testdoc.text.addElement(p)
    # SAVE THE FILE IN PATHS[1] = TARGET
    testdoc.save(os.path.join(nlgmassfile_paths[1],fn))

for fn in combdict.keys(): save_odf(fn)



# In[59]:


def order_stories(d):
    return [(k,d[k]) for k in sorted(list(d.keys()),reverse=True)]

combdict = dict(combined_files)

for fn,d in combdict.items():#zip(commonfilenames,combined_files):
    fn = os.path.splitext(fn)[0]
#     newpath = os.path.join(paths[0],'%s_combined_%s.odt' % (fn,today))
    newpath = os.path.join(nlgmassfile_paths[1],'%s.odt' % fn)



# # Simple Copying 

# ## Imports

# In[60]:


import os, sys, shutil,datetime,re
now = datetime.datetime.now()
today = datetime.datetime.today().date()
todaystr = str(today).replace('-','_')


# ## Set up Source and Target Directories to Copy

# In[61]:


paths_,drss


# In[62]:


# # srctgt = '/run/media/ngunther/PortFiles;/home/ngunther/Documents/NicholasGunther'.split(';')
# srctgt = r'C:\Users\nlgun\Documents;E:/'.split(';')
# srctgt = r'C:\Users\nlgun;E:/'.split(';')
# # srctgt = r'C:\Users\nlgun;K:/'.split(';')
# srctgt


# In[63]:


# srcdr,tgtdr = [os.path.join(dr,stub,'PortFiles') for dr,stub in zip(srctgt,('Documents',''))]
# # print(srctgt,srcdr,tgtdr,list(zip(('Documents',''),srctgt)))

# # srcdr,tgtdr = [os.path.join(dr,'PortFiles') for dr in srctgt]
# # srcdr,tgtdr = tgtdr,srcdr  # to reverse
# for dr in (srcdr,tgtdr):
#     assert os.path.isdir(dr), "% s isn't a directory" % dr
# print('The source directory is %s and the target directory is %s' % (srcdr,tgtdr))


# In[64]:


exotic = 0 # for Linux Desktop in CT

# srctgt = '/run/media/ngunther/PortFiles;/home/ngunther'.split(';')
# srctgt = r'C:\Users\nlgun;D:/'.split(';')
#srcdr,tgtdr = [os.path.join(dr,'PortFiles/NLGFiles/NLGMassFiles') for dr in srctgt]
samedrs = 'Downloads;.ipynb_checkpoints'.split(';')


# srcdrs,tgtdrs = [[os.path.join(dr,enddr) for enddr in samedrs] for dr in srctgt]
# for a,b in zip((srcdrs,tgtdrs),(srcdr,tgtdr)): a.append(b)
# print(srcdrs,tgtdrs)
# 
# if exotic:
#     diffdrs = '.ipynb_checkpoints;Documents/.ipynb_checkpoints'.split(';')
#     adddrs = [os.path.join(dr,enddr) for enddr,dr in zip(diffdrs,srctgt)]
#     # if none
#     adddrs = []
#     print(adddrs)

# In[65]:


srcdrs,tgtdrs = [drs[1:] for drs in drss]
srcdrs,tgtdrs


# In[66]:


# OLD FOR VERIFICATION!!!! DO NOT RUN

# [old.append(new) for old,new in zip((srcdrs,tgtdrs),adddrs)]
# [old.append(new) for old,new in zip((srcdrs,tgtdrs),(srcdr,tgtdr))]


# srcdrs,tgtdrs = tgtdrs,srcdrs
print(srcdrs,tgtdrs)


# In[67]:


# srcdr,tgtdr = [os.path.join(dr,'PortFiles') for dr in srctgt]
# srcdr,tgtdr = tgtdr,srcdr  # to reverse
assert all([os.path.isdir(dr) for drs in (srcdrs,tgtdrs) for dr in drs])
print('The source directory is %s and the target directory is %s' % (srcdrs,tgtdrs))


# srctgt = '/run/media/ngunther/PortFiles;/home/ngunther/Documents/NicholasGunther'.split(';')
# srcdr,tgtdr = [os.path.join(dr,'PortFiles') for dr in srctgt]
# assert all([os.path.isdir(dr) for dr in (srcdr,tgtdr)])

# srcpath,tgtpath = '/home/ngunther/Documents/NicholasGunther/PortFiles/output_compare.txt;/run/media/ngunther/PortFiles/PortFiles/output_compare.txt'.split(';')
# testfilepairs(srcpath,tgtpath,datetime.datetime(2021,1,1))
# mtime_(srcpath),mtime_(tgtpath),testfilepairs(srcpath,tgtpath,datetime.datetime(2021,7,25))

# srcpath,tgtpath = '/run/media/ngunther/PortFiles/PortFiles/addressBook.ods;/home/ngunther/Documents/NicholasGunther/PortFiles/addressBook.ods'.split(';')
# testfilepairs(srcpath,tgtpath,datetime.datetime(2021,1,1))

# In[68]:


srcdrs[0].split(os.sep)[-1]


# # Set up Source and Target Directories

# In[69]:


drss4simplecopy = [drs[1:] for drs in drss] # KEEP THE SAME DIRECTORIES TO COPY


# In[70]:


# os.path.abspath(srctgtdrs[0][-1])


# In[71]:


# srctgtdrs = [srcdrs,tgtdrs]

# # OPTIONAL!!
# srctgtdrs.reverse()

# for a, b in zip(srctgtdrs,drss4simplecopy):
#     assert set(ngutls.lm(os.path.abspath,a))==set(ngutls.lm(os.path.abspath,b)),print('%s is not %s' %(a,b))


# # Set Up Tests for When to Copy a File Pair 

# In[72]:


drss4simplecopy


# In[73]:


mtime_ = lambda path: datetime.datetime.fromtimestamp(os.path.getmtime(path))
def testfilepairs(srcpath,tgtpath,cutoff = None,future = now): # returns True = copy, False = don't copy
    if not os.path.isfile(srcpath): print('This path does not exist %s' % srcpath)
    else:
        srcmtime = mtime_(srcpath)
        if re.search(r'\.eml$|venv',os.path.splitext(srcpath)[-1]): return False # omit certain files
        if srcmtime > future: return False
        if cutoff and cutoff > srcmtime: return False # if srcpath file is too early, ignore it - don't copy
        elif not os.path.isfile(tgtpath): return True # if tgtpath doesn't exist, copy
        else: return mtime_(tgtpath) < srcmtime # only copy if srcpath is modified after tgtpath


# # Copy 

# In[74]:


for i,srctgtdr in enumerate(zip(*drss4simplecopy)):
    dirtuple = tuple(srctgtdr)
    print(i,'Will copy from %s to %s' % dirtuple)
    for dr in dirtuple:
        assert os.path.isdir(dr)


# In[ ]:


# srctgtdrs.reverse()
print(f'Copy on {today}')
exclude = 'System Volume Information,RECYCLE.BIN,Recycled,Thumbs.db,NLGMassFiles,PWPWeb,PWPWebdup,FamilyWeb'.split(',')
shallow_list =  'Downloads Holidays .ipynb_checkpoints NLGMassFiles'.split()
keep_list = 'Kindle'.split()
directories2exclude = 'legacy'.split()

cutoff = datetime.datetime(2020,1,1)

print('Excluding %s' % exclude, 'Shallow copy only %s' % ', '.join(shallow_list))

for srcdr,tgtdr in zip(*drss4simplecopy):
    copied,problems = [],[]
    print('Copying from %s to %s' % (srcdr,tgtdr))
    problemfiles = []
    srclen,tgtlen = [len(dr.split(os.sep)) for dr in (srcdr,tgtdr)]
    i = 0
    for root, dirs, files in os.walk(srcdr):
        [dirs.remove(d) for d in list(dirs) if d in exclude]
#         directory = srcdr.split(os.sep)[-1]
#         print(directory)
        curdir = os.path.basename(root)
        tentative_exclude = any([re.search('(?i)'+dr,curdir) for dr in shallow_list])
        keep = any([re.search('(?i)'+dr,root) for dr in keep_list]) # allow full tree for certain directories
        if tentative_exclude and not keep:
            print('Only copy top of %s from %s in %s' % (curdir,root,srcdr))
            dirs[:]=[]
        srcrelpath = os.sep.join(root.split(os.sep)[srclen:])
        tgtrelpath = os.path.join(tgtdr,srcrelpath)
        #print(os.path.join(tgtdr,tgtrelpath))
        srcpaths, tgtpaths = [[os.path.join(relpath,file) for file in files] for relpath in (root,tgtrelpath)]
        for srcpath in srcpaths:
            if not os.path.isfile(srcpath): print("%s is not a file" % srcpath)
        for srcpath,tgtpath in zip(srcpaths,tgtpaths):
            #print(srcpath,r'\n',tgtpath)
            #print(testfilepairs(srcpath,tgtpath,datetime.datetime(2021,1,1)),r'\n'*2)
            if testfilepairs(srcpath,tgtpath,cutoff):
                try:
                    tgtdirname = os.path.dirname(tgtpath)
                    if not os.path.isdir(tgtdirname): os.makedirs(tgtdirname) # critical to create whole paths
                    shutil.copy2(srcpath,tgtpath)
                    copied.append('source: %s; target: %s' % (srcpath,tgtpath))
                except Exception as e: problemfiles.append('source: %s; target: %s %s' % (srcpath,tgtpath,str(e)))
#         break
    for ar,fn in zip((copied,problemfiles),'copied problems'.split()):
        if ar:
            with open(os.path.join(tgtdr,'%s_%s.txt' % (fn,todaystr)),'w',encoding='utf-8') as f: f.write(r'\n'.join(ar))


# In[ ]:


srctgtdrs = (srcdrs,tgtdrs)
print(srctgtdrs)


# In[ ]:





# ## Consolidated 

# In[ ]:


from datetime import datetime
import os, sys, shutil,re
now = datetime.now()
today = datetime.today().date()
todaystr = str(today).replace('-','_')

mtime_ = lambda path: datetime.fromtimestamp(os.path.getmtime(path))
def testfilepairs(srcpath,tgtpath,cutoff = None,future = now): # returns True = copy, False = don't copy
    if not os.path.isfile(srcpath): print('This path does not exist %s' % srcpath)
    else:
        srcmtime = mtime_(srcpath)
        if re.search(r'\.eml$|venv',os.path.splitext(srcpath)[-1]): return False # omit certain files
        if srcmtime > future: return False
        if cutoff and cutoff > srcmtime: return False # if srcpath file is too early, ignore it - don't copy
        elif not os.path.isfile(tgtpath): return True # if tgtpath doesn't exist, copy
        else: return mtime_(tgtpath) < srcmtime # only copy if srcpath is modified after tgtpath

# srcdr,tgtdr = r'D:\PortFiles;C:\\Users\\nlgun\\Documents\\PortFiles'.split(';')
# srcdr,tgtdr = r'D:\Downloads;C:\\Users\\nlgun\\Downloads'.split(';')
# srcdr,tgtdr = r'D:\.ipynb_checkpoints;C:\Users\\nlgun\.ipynb_checkpoints'.split(';')
srcdrs,tgtdrs = [[dr] for dr in (srcdr,tgtdr)]
srctgtdrs = [srcdrs,tgtdrs]

baselength = len(os.path.normpath(srcdr).split(os.sep))

# srctgtdrs.reverse()
exclude = 'System Volume Information,RECYCLE.BIN,Recycled,Thumbs.db'.split(',')
shallow_list =  'Downloads .ipynb_checkpoints NLGMassFiles'.split()
keep_list = 'Kindle'.split()
directories2exclude = 'legacy'.split()

cutoff = datetime(2020,1,1)

print(*[''.join((text,': ',addition,'\n'))
    for text, addition in zip('Excluding;Shallow copy only;Full copy'.split(';'),
        ([', '.join(l) for l in (exclude, shallow_list, keep_list)]))])

for srcdr,tgtdr in zip(*srctgtdrs):
    copied,problems = [],[]
    print('Copying from %s to %s' % (srcdr,tgtdr))
    problemfiles = []
    srclen,tgtlen = [len(os.path.normpath(dr).split(os.sep)) for dr in (srcdr,tgtdr)]
    i = 0
    for root, dirs, files in os.walk(srcdr):
#         [dirs.remove(d) for d in list(dirs) if d in exclude]
#         directory = os.path.normpath(srcdr).split(os.sep)[-1]
#         print(directory)
        curdir = os.path.basename(root)
        tentative_exclude = any([re.search('(?i)'+dr,curdir) for dr in shallow_list])
        keep = any([re.search('(?i)'+dr,root) for dr in keep_list]) # allow full tree for certain directories
        if tentative_exclude and not keep:
            print('Only copy top of %s from %s in %s' % (curdir,root,srcdr))
            dirs[:]=[]
        srcrelpath = os.sep.join(os.path.normpath(root).split(os.sep)[srclen:])
        tgtrelpath = os.path.join(tgtdr,srcrelpath)
        #print(os.path.join(tgtdr,tgtrelpath))
        srcpaths, tgtpaths = [[os.path.join(relpath,file) for file in files] for relpath in (root,tgtrelpath)]
        for srcpath in srcpaths:

            if not os.path.isfile(srcpath):
                print("%s is not a file" % srcpath)

        for srcpath,tgtpath in zip(srcpaths,tgtpaths):
            #print(srcpath,r'\n',tgtpath)
            #print(testfilepairs(srcpath,tgtpath,datetime(2021,1,1)),r'\n'*2)
            if testfilepairs(srcpath,tgtpath,cutoff):
#                 print(mtime_(srcpath),mtime_(tgtpath))
                try:
                    tgtdirname = os.path.dirname(tgtpath)
                    if not os.path.isdir(tgtdirname): os.mkdir(tgtdirname)
                    shutil.copy2(srcpath,tgtpath)
                    copied.append('source: %s; target: %s' % (srcpath,tgtpath))
                except: problemfiles.append('source: %s; target: %s' % (srcpath,tgtpath))
#         break
    for ar,fn in zip((copied,problemfiles),'copied problems'.split()):
        if ar:
            with open(os.path.join(tgtdr,'%s_%s.txt' % (fn,todaystr)),'w') as f: 
                f.write(r'\n'.join(ar))


# In[ ]:


print(problemfiles)
    #print(root,r'\n',paths)
    #i+=1
    #if i > 12: break


# In[ ]:


ar = []
path = os.path.join(paths[1],'..','..')


# In[ ]:


os.path.normpath(paths[1]).split(os.sep)


# In[ ]:


pfiles = os.path.abspath(path)
for root,drs,files in os.walk(pfiles):
    ar.append((root,files))


# In[ ]:


print(1,
     2)
x = 3
k' = {x}'


# In[ ]:


ar[:100]


# In[ ]:


pth = r'D:\PortFiles\NLGFiles\NLGMassFiles\Diary.odt'
pth1 = r'D:\PortFiles\NLGFiles\NLGMassFiles\Diary.odt'
print(mtime_(pth),mtime_(pth1))
# testfilepairs(pth,pth1)


# In[ ]:




