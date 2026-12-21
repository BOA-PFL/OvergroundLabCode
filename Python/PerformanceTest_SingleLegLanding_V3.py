# -*- coding: utf-8 -*-
"""
Created on Thu Jul  9 13:55:28 2020

@author: Daniel.Feeney
"""

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import os
import scipy.signal as sig
import tkinter as tk
from tkinter import messagebox
from OvergroundFunctions import (findLandings, movAvgForce, movSDForce,
                                 findBW, findStabilization,
                                 loadProcessingDecisions, saveProcessingDecision)


# Define constants and options
fThresh = 40 #below this value will be set to 0.
minOffPlate = 300 # frames the foot must be off FP1 before a landing (1.5 sec at 200 Hz); shorter = misstep
save_on = 1 #will write to spreadsheet if 1 entered
# 0 = no data check, nothing is asked or recorded
# 1 = ask only about trials with no recorded decision (the normal setting)
# 2 = re-review EVERY trial, including ones previously rejected. Use after
#     changing processing, when earlier decisions may no longer hold. This
#     mode is good for reruning files with a different threshold or examining
#     files after a different filter has been applied.
data_check = 1

# Read in balance file
fPath = 'C:\\Users\\bethany.kilpatrick\\BOA Technology Inc\\PFL Team - General\\Testing Segments\\Medical\\2026_Mechanistic_KneeBraceStiffness_Bauerfiend\\Overground\\'
fileExt = r".txt"
entries = [fName for fName in os.listdir(fPath) if fName.endswith(fileExt) and fName.count('SL') and not fName.startswith('0_')]

# Names this script's decision file, 0_ProcessingDecisions_<scriptName>.csv.
# One data folder is often read by several scripts, and a trial that is no
# good for one analysis can be fine for another, so each keeps its own
# record rather than one script's rejection governing the rest.
scriptName = 'SingleLegLanding_V3'

# Data-quality decisions recorded by previous runs of this script. Loading
# these is what stops a trial being judged twice. Rejected files are left
# where they are so they can still be opened and looked at - it is this
# record, not the folder, that decides what gets processed.
decisions = loadProcessingDecisions(fPath, scriptName)

# Results from an out-of-date copy of this script will not match anyone
# else's. Asked only when nothing has been decided here yet: a decision file
# means the question was answered on an earlier run of this dataset.
if len(decisions) == 0:
    # Give this dialog its own window and put it in front. It is the first
    # thing the script does, so unlike the data check further down there is no
    # figure on screen to pull focus, and a borrowed default root can open the
    # box behind Spyder - which just looks like the script has hung.
    dialogRoot = tk.Tk()
    dialogRoot.withdraw()
    dialogRoot.attributes('-topmost', True)
    upToDate = messagebox.askyesno("Question", "Is this script up to date with main?",
                                   parent = dialogRoot)
    dialogRoot.destroy()
    # A plain error rather than SystemExit: these scripts get run a cell at a
    # time, and SystemExit can take the console with it. This stops just as
    # firmly, prints the reason, and leaves the console alone.
    if upToDate == False:
        raise RuntimeError('Pull this script from main before processing')

### set plot font size ###
SMALL_SIZE = 14
MEDIUM_SIZE = 16
BIGGER_SIZE = 18

plt.rc('font', size=SMALL_SIZE)          # controls default text sizes
plt.rc('axes', titlesize=SMALL_SIZE)     # fontsize of the axes title
plt.rc('axes', labelsize=MEDIUM_SIZE)    # fontsize of the x and y labels
plt.rc('xtick', labelsize=SMALL_SIZE)    # fontsize of the tick labels
plt.rc('ytick', labelsize=SMALL_SIZE)    # fontsize of the tick labels
plt.rc('legend', fontsize=SMALL_SIZE)    # legend fontsize
plt.rc('figure', titlesize=BIGGER_SIZE)  # fontsize of the figure title

# ______________________________________________________________________________
# Functions
def removeMissteps(force, landings, minOffPlate):
    """
    Remove landings that are missteps rather than true single leg landings.

    A true landing comes after the subject has stepped off the plate and back
    up onto the box, so the foot is off the plate for several seconds. A
    misstep (stepping off the plate after a landing and straight back on) has
    only a short time off the plate before the re-contact, and a much lower
    impact peak. A landing is removed when the force was zero for fewer than
    minOffPlate frames immediately before it.

    The zero stretch before the first landing can be cut short by the start
    of the recording, so a landing whose zero stretch runs back to the start
    of the trial is always kept.

    Checked across all 30 SL trials of the knee brace stiffness study:
    true landings mid-trial had 396+ frames off the plate, while the 6
    missteps had 10-175 frames off and impact peaks of 923-1584 N (true
    landings 1726+ N).

    Parameters
    ----------
    force : numpy array
        vertical force from the landing plate, values below fThresh set to 0
    landings : list
        landing indices from findLandings
    minOffPlate : int
        fewest frames the force must be zero before a landing

    Returns
    -------
    goodLand : list
        landing indices with the missteps removed
    missteps : list
        landing indices that were removed as missteps

    """
    goodLand = []
    missteps = []

    for landIdx in landings:
        # Count back from the landing to where the foot was last on the plate
        offFrames = 0
        jj = landIdx
        while jj >= 0 and force[jj] == 0:
            offFrames = offFrames + 1
            jj = jj - 1

        reachedStart = jj < 0

        if offFrames < minOffPlate and reachedStart == False:
            missteps.append(landIdx)
        else:
            goodLand.append(landIdx)

    return [goodLand, missteps]


## Preallocation
stabilization = []
sdFz = []
subName = []
movements = []
tmpConfig = []
order = []

RankleEvMom = []
RankleInMom = []

RkneeABDMom = []
RkneeADDMom = []
RkneeAbAdROM = []

for fName in entries:
    # try:
        """
        loop through the selected files and obtain values for stabilization time
        Start by looping through files and getting meta data
        Then loop through landings on the force plate for stabilization time
        """
        # Clear the previous trial's cyclic detections. They are assigned
        # inside conditionals, so a trial that skips a detection would keep
        # the last trial's events and be processed against them silently.
       
        landings = []

        dat = pd.read_csv(fPath+fName,sep='\t', skiprows = 8, header = 0)
        print('Processing:',fName)

        # The collection frequency comes from the file header rather than
        # being assumed. Line 4 of the export reads "200.000 // Sampling
        # rate"; skiprows=[2] drops the source-file line, which carries four
        # fields rather than two, and the blank line is skipped by pandas.
        descr = pd.read_csv(fPath + fName, sep = '\t', nrows = 5, header = None,
                            skiprows = [2])
        frequency = float(descr.iloc[2, 0])

        
        ##Parse file name into subject and configuration 
        config = fName.split(sep = "_")[1]
        tmpMove = fName.split(sep = "_")[2] 
        forder = fName.split(sep = "_")[3][0]
        # Filter force
        forceZ = np.array(dat.FP1_GRF_Z)
        forceZ[forceZ<fThresh] = 0 
        
        ## find the landings and offs of the FP as vectors
        # Single-leg landings are discrete, so the strict detection
        # applies: 300 N still present ten samples on, and no second
        # landing inside 300 samples
        landings = findLandings(forceZ, fThresh, confirmForce = 300, minGap = 300)

        # minGap only spaces landings from each other, so a misstep 1.5+ sec
        # after a landing (e.g. SteveGibson_OG_SL_3 at frame 15587) still
        # passes. Remove contacts that follow only a short time off the plate
        [landings, missteps] = removeMissteps(forceZ, landings, minOffPlate)
        if len(missteps) > 0:
            print('Removed misstep(s) at frame(s):', missteps)

        
        # A trial rejected in a previous run is skipped. The file is still
        # there to open and look at: the recorded decision governs, not the
        # folder
        priorDecision = decisions.get(fName, '')
        if priorDecision == 'bad' and data_check != 2:
            print('Previously excluded, skipping: ' + fName)
            continue

        ## For each landing, calculate rolling averages and time to stabilize
        answer = True # if data check is off.
        if priorDecision == 'good' and data_check == 1:
            print('Previously accepted, not asking again: ' + fName)
        elif data_check >= 1:
            # The 2x2 grid was already the right size for four panels, but
            # there was no layout call and no figure size, and the y labels
            # were repeating the titles - "Moment (Nm)" on three of them.
            # Each panel now has a title saying what it is and a y label
            # saying the unit.
            fig, axes = plt.subplots(2, 2, figsize = (12, 7),
                                     constrained_layout = True)
            fig.suptitle(fName)

            # Every metric in this script is taken from the landing to
            # landing + 200 samples, and that window was not drawn at all -
            # which is most of what the question below is asking about. The
            # 200 mirrors the literal used throughout the analysis loop.
            # Shaded before the traces so they draw over it.
            allPanes = axes.flatten()
            for landIdx in landings:
                windowEnd = landIdx + 200
                for pane in allPanes:
                    pane.axvspan(landIdx, windowEnd, color = 'tab:orange',
                                 alpha = 0.15)

            axes[0, 0].plot(forceZ)
            axes[0, 0].plot(landings, forceZ[landings], 'go', label = 'Landing')
            # Removed missteps are drawn so the check can confirm they were
            # not true landings
            axes[0, 0].plot(missteps, forceZ[missteps], 'rx', markersize = 10,
                            label = 'Misstep (removed)')
            axes[0, 0].axvspan(np.nan, np.nan, color = 'tab:orange', alpha = 0.15,
                               label = 'Analysis window')
            axes[0, 0].legend(fontsize = 8, loc = 'upper right')
            axes[0, 0].set_title('Vertical GRF  (FP1)')
            axes[0, 0].set_ylabel('Force (N)')

            axes[0, 1].plot(dat.RAnkleMoment_Frontal)
            axes[0, 1].set_title('Right ankle In/Ev moment')
            axes[0, 1].set_ylabel('Moment (Nm)')
            axes[0, 1].set_ylim([-200, 200])

            axes[1, 0].plot(dat.RKneeMoment_Sagittal)
            axes[1, 0].set_title('Right knee Flex/Ex moment')
            axes[1, 0].set_ylabel('Moment (Nm)')
            axes[1, 0].set_ylim([-200, 200])
            axes[1, 0].set_xlabel('Sample')

            axes[1, 1].plot(dat.RKneeMoment_Frontal)
            axes[1, 1].set_title('Right knee AB/AD moment')
            axes[1, 1].set_ylabel('Moment (Nm)')
            axes[1, 1].set_ylim([-200, 200])
            axes[1, 1].set_xlabel('Sample')

            # Drawn before the dialog opens, so the window does not come up
            # blank behind the question.
            plt.show(block = False)
            plt.pause(0.1)

            answer = messagebox.askyesno("Question","Is data clean?")
            plt.close('all')

        # Record the decision straight away, inside the loop, so a run that
        # fails later keeps every decision made so far
        if priorDecision == '' or data_check == 2:
            tmpName = fName.split(sep = "_")[0]
            if answer == False:
                print('Adding file to bad file list')
                saveProcessingDecision(fPath, scriptName, fName, 'bad',
                                       Subject=tmpName, Config=config,
                                       reason='rejected at the data check')
            else:
                saveProcessingDecision(fPath, scriptName, fName, 'good',
                                       Subject=tmpName, Config=config)
        
        if answer == True:
            plt.close('all')
            print('Estimating point estimates')
        
            for landing in landings:
                try:
                    
                    sdFz.append(np.std(forceZ[landing + 100 : landing + 400]))
                    avgF = movAvgForce(forceZ, landing, landing + 200, 10)
                    sdF = movSDForce(forceZ, landing, landing + 200, 10)
                    subBW = findBW(avgF)
                    
                    try:
                        stabilization.append(findStabilization(avgF, sdF, subBW)/frequency)
                    except:
                        stabilization.append('NaN')
                    #tmpStab = findStabilization(avgF, sdF)
                    movements.append(tmpMove)
                    subName.append(fName.split(sep = "_")[0])
                    tmpConfig.append(config)
                    order.append(forder)
                   
                    ###   ---- Pk Moments ---- ##
                    if np.isnan(sum(dat.RKneeMoment_Frontal[landing : landing + 200])):
                        RankleInMom.append(np.nan)
                        RankleEvMom.append(np.nan)
                    else:
                        RankleInMom.append(max(dat.RAnkleMoment_Frontal[landing : landing + 200]))
                        RankleEvMom.append(min(dat.RAnkleMoment_Frontal[landing : landing + 200]))
                   
                    if np.isnan(sum(dat.RKneeMoment_Frontal[landing : landing + 200])):
                        RkneeABDMom.append(np.nan)
                        RkneeADDMom.append(np.nan)
                    else:
                        RkneeABDMom.append(min(dat.RKneeMoment_Frontal[landing : landing + 200]))
                        RkneeADDMom.append(max(dat.RKneeMoment_Frontal[landing : landing + 200]))
                        
                    if np.isnan(sum(dat.RKneeAngle_Frontal[landing : landing + 200])):
                        RkneeAbAdROM.append(np.nan)
                    else:
                        RkneeAbAdROM.append(max(dat.RKneeAngle_Frontal[landing : landing + 200]) - min(dat.RKneeAngle_Frontal[landing : landing + 200]))

               
                   
                    
                    
                except:
                    print(landing, fName)
           

 



outcomes = pd.DataFrame({'Subject':list(subName), 'Config': list(tmpConfig), 'Order': list(order), 'Movement':list(movements), 'StabTime': list(stabilization), 'sdFz':list(sdFz),
                          'RankleEvMom':list(RankleEvMom), 'RankleInMom':list(RankleInMom),  'RkneeADDMom': list(RkneeADDMom), 
                          'RkneeABDMom':list(RkneeABDMom), 'RkneeAbAdROM':list(RkneeAbAdROM)})


if save_on == 1 and data_check < 2:
    # Note: written fresh each run, never appended. Appending duplicates
    # every row when a study is re-processed after more data is collected.
    outcomes.to_csv(fPath + '0_OGStabilization.csv',header=True,index=False) 


