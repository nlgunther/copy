"""Frozen notebook code: the correctness oracle for copyindate's `notebook` plugins.

Source: runjupyter/copyindate091926_newmachine_one_run_path.py (nbconvert of the
.ipynb, 2026-12-05). Cell bodies are copied verbatim. The only edits wrap
top-level cells in functions so that their globals (paths, lists, now, today)
become parameters; each edit is marked "# ORACLE:". Never imported by the package.

similarity.py, proc_docs.py and nlgutls.py beside this file are copies of the
PyLibNLG libraries the notebook imports (from the copy repo's oldcode/).
"""
import os, re, shutil, datetime

import similarity as sim
import proc_docs as proc, nlgutls as ngutls
lm, lf = ngutls.lm, ngutls.lf

from odf.opendocument import OpenDocumentText
from odf.text import P
from odf import teletype


# ---- cell 8 --------------------------------------------------------------------
def hindex(s):
    m = proc.hashlib.sha256()
    m.update(s.encode())
    return m.hexdigest()

convert = lambda text: re.sub(r'\W','',str(text).strip()).lower()

convert_tkn = lambda text: re.sub(r'\s+',' ',re.sub(r'^\s*<.{1,20}>|[^\w ]',' ',str(text).strip().lower())).strip()

fsim = lambda row: sim.similarity(*row) # given a list of two lists of tokens, separate the lists and apply sim
fsim_list = lambda row: fsim(lm(lambda s: s.split(),row)) # given a list of stories, split each and apply fsim

get_commonkeys = lambda srcdict,tgtdict: list(set(srcdict.keys()) & set(tgtdict.keys()))


# ---- cell 17 -------------------------------------------------------------------
def odt_filter(p):  # ORACLE: the filter lambda from cell 17, named
    return (os.path.splitext(p)[-1]=='.odt'
                # IGNORE files that are dated or are labeled as copies
                # COMMENT this out to see all unique odt files
                and not re.search(r'(?i)\d{3}\d+|copy',p))


# ---- cell 22 -------------------------------------------------------------------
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


# ---- cell 36 -------------------------------------------------------------------
def save_odf(fn, combdict, nlgmassfile_paths):  # ORACLE: globals combdict, nlgmassfile_paths as parameters
    d = combdict[fn]
    ar=[]
    for k,v in sorted(d.items(),reverse=True):
        lines = [proc.re.sub(r'\n+','\n',l.encode().decode().strip()) for l in v if l.strip()]
        # changed to have separate paragraphs for each line, so can re-parse next time
        ar.extend(['<%i/%i/%i>' % (k.month,k.day,k.year) + l for l in lines])#''.join(lines))
    testdoc = OpenDocumentText()
    for e in ar:
        p = P()
        teletype.addTextToElement(p,e)
        testdoc.text.addElement(p)
    # SAVE THE FILE IN PATHS[1] = TARGET
    testdoc.save(os.path.join(nlgmassfile_paths[1],fn))


# ---- cells 17-36 with SAVE_LEGACY = False ------------------------------------------
def run_merge(nlgmassfile_paths):  # ORACLE: the merge cells, in order, as one function
    filenames = [ngutls.lf(odt_filter, os.listdir(path)) for path in nlgmassfile_paths]
    sourceset,targetset = ngutls.lm(set,filenames)
    commonfilenames = list(sourceset & targetset)
    uniquesourcefilenames = list(sourceset - targetset)
    if uniquesourcefilenames:
        uniquepathpairs_ = [[os.path.join(path,fn) for fn in uniquesourcefilenames] for path in nlgmassfile_paths] # first path, then files
        uniquepathpairs = list(zip(*uniquepathpairs_)) # zip source file (exists), target file (doesn't exist)
        for sourcepath,targetpath in uniquepathpairs:
            shutil.copy2(sourcepath,targetpath)

    def combine_files_(fn,paths = nlgmassfile_paths):
        return combine_file_dicts(*[proc.get_dict_from_file(os.path.join(path,fn)) for path in paths])

    combined_files,problems = [],[]
    for fn in commonfilenames:
        try: combined_files.append((fn,combine_files_(fn)))

        except:
            problems.append(fn)

    combdict = dict(combined_files)
    for fn in combdict.keys(): save_odf(fn, combdict, nlgmassfile_paths)
    return sorted(uniquesourcefilenames), sorted(combdict), sorted(problems)  # ORACLE: results returned


# ---- cell 52 -------------------------------------------------------------------
def make_testfilepairs(now):  # ORACLE: closure so `future = now` is a parameter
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

    return testfilepairs


# ---- cell 55 -------------------------------------------------------------------
def run_mirror(drss4simplecopy, exclude, shallow_list, keep_list, cutoff, now, todaystr):  # ORACLE: globals as parameters
    testfilepairs = make_testfilepairs(now)  # ORACLE
    for srcdr,tgtdr in zip(*drss4simplecopy):
        copied,problems = [],[]
        print('Copying from %s to %s' % (srcdr,tgtdr))
        problemfiles = []
        srclen,tgtlen = [len(dr.split(os.sep)) for dr in (srcdr,tgtdr)]
        i = 0
        for root, dirs, files in os.walk(srcdr):
            [dirs.remove(d) for d in list(dirs) if d in exclude]
            curdir = os.path.basename(root)
            tentative_exclude = any([re.search('(?i)'+dr,curdir) for dr in shallow_list])
            keep = any([re.search('(?i)'+dr,root) for dr in keep_list]) # allow full tree for certain directories
            if tentative_exclude and not keep:
                print('Only copy top of %s from %s in %s' % (curdir,root,srcdr))
                dirs[:]=[]
            srcrelpath = os.sep.join(root.split(os.sep)[srclen:])
            tgtrelpath = os.path.join(tgtdr,srcrelpath)
            srcpaths, tgtpaths = [[os.path.join(relpath,file) for file in files] for relpath in (root,tgtrelpath)]
            for srcpath in srcpaths:
                if not os.path.isfile(srcpath): print("%s is not a file" % srcpath)
            for srcpath,tgtpath in zip(srcpaths,tgtpaths):
                if testfilepairs(srcpath,tgtpath,cutoff):
                    try:
                        tgtdirname = os.path.dirname(tgtpath)
                        if not os.path.isdir(tgtdirname): os.makedirs(tgtdirname) # critical to create whole paths
                        shutil.copy2(srcpath,tgtpath)
                        copied.append('source: %s; target: %s' % (srcpath,tgtpath))
                    except Exception as e: problemfiles.append('source: %s; target: %s %s' % (srcpath,tgtpath,str(e)))
        for ar,fn in zip((copied,problemfiles),'copied problems'.split()):
            if ar:
                with open(os.path.join(tgtdr,'%s_%s.txt' % (fn,todaystr)),'w',encoding='utf-8') as f: f.write('\n'.join(ar))
