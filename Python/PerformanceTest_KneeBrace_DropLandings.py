# -*- coding: utf-8 -*-
"""
Created on Tue Dec  8 2026

@author: Bethany.Kilpatrick

Notes:
    Drop landing (DL) analysis for the knee brace stiffness study. Restructured
    from PerformanceTest_KneeBrace_DropLandings.py (2026_Performance_StokoII)
    to follow the outline and data checks of PerformanceTest_SingleLegLanding_V3.py

    Drop landing (DL) and skater jump (Skater) trials are processed here

    DL: the landing leg is assumed to be on FP1, and COM work uses FP1 + FP2
    Skater: the plate with the larger vertical force (FP3 or FP4) is used for
    both events and COM work
    For both, the right side joint variables are extracted (same as the
    original drop landing script)

    Changes from the original drop landing script:
        - Landing/takeoff detection uses the single leg landing checks: force
          must exceed 300 N 10 frames after contact, landings must be 300
          frames apart, and force must stay 0 for 10 frames after takeoff
        - Each landing is paired with the first takeoff that follows it; a
          landing without a takeoff before the next landing is skipped
        - Joint variables are no longer NaN-filled with 0: a landing window
          containing NaN returns NaN for that joint metric (as in single leg)
        - COMwk now takes takeoffs and frequency as inputs instead of reading
          globals
        - Contact time and impulse use the sampling rate from the file header
          instead of a hard coded 200 Hz
        - hipABDrom is now computed from the hip frontal ANGLE (it was
          previously computed from the hip frontal moment)
        - Data-quality decisions are recorded in
          0_ProcessingDecisions_KneeBrace_DropLandings.csv (via
          OvergroundFunctions) instead of a bad file list, following
          PerformanceTest_SingleLegLanding_V3
        - The outcomes csv is written fresh each run, never appended
"""

# Import Libraries
import pandas as pd
import numpy as np
import scipy.integrate as integrate
import matplotlib.pyplot as plt
import os
import sys
import tkinter as tk
from tkinter import messagebox

# This script lives in the study folder rather than the OvergroundLabCode
# repo, so the repo's Python folder is added to the path to reach the shared
# decision helpers. Note: this is the local checkout location on this machine -
# update it if the repo is somewhere else
sys.path.append('C:\\Users\\bethany.kilpatrick\\OneDrive - BOA Technology Inc\\Documents\\GitHub\\OvergroundLabCode\\Python')
from OvergroundFunctions import (loadProcessingDecisions, saveProcessingDecision)

pd.options.mode.chained_assignment = None  # default='warn'

# ______________________________________________________________________________
# Define constants and options
fThresh = 80            # below this value force will be set to 0 [N]
landThresh = 300        # force 10 frames after contact must exceed this to count as a landing [N]
minLandSep = 300        # minimum frames between landings (1.5 sec at 200 Hz)
save_on = 1             # will write to spreadsheet if 1 entered
# 0 = no data check, nothing is asked or recorded
# 1 = ask only about trials with no recorded decision (the normal setting)
# 2 = re-review EVERY trial, including ones previously rejected. Use after
#     changing processing, when earlier decisions may no longer hold. This
#     mode is good for reruning files with a different threshold or examining
#     files after a different filter has been applied.
data_check = 1

fPath = 'C:\\Users\\bethany.kilpatrick\\BOA Technology Inc\\PFL Team - General\\Testing Segments\\Medical\\2026_Mechanistic_KneeBraceStiffness_Bauerfiend\\Overground\\'
fileExt = r".txt"
entries = [fName for fName in os.listdir(fPath) if fName.endswith(fileExt) and ('_dl_' in fName.lower() or '_skater_' in fName.lower()) and not fName.startswith('0_')]

# Names this script's decision file, 0_ProcessingDecisions_<scriptName>.csv.
# One data folder is often read by several scripts, and a trial that is no
# good for one analysis can be fine for another, so each keeps its own
# record rather than one script's rejection governing the rest.
scriptName = 'KneeBrace_DropLandings'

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
def findLandings(force, fThresh, landThresh, minLandSep):
    """
    This function finds the landings from force plate data
    it uses a heuristic to determine landings from when the thresholded force
    is 0 and then breaches a threshold. To reject small taps/steps on the
    plate, the force 10 frames after contact must exceed landThresh, and
    landings must be at least minLandSep frames apart.

    Parameters
    ----------
    force : numpy array
        Vertical force from force plate (values below fThresh set to 0).
    fThresh : int
        Value force has to be greater than to count as a takeoff/landing
    landThresh : int
        Value force has to exceed 10 frames after contact [N]
    minLandSep : int
        Minimum number of frames between consecutive landings

    Returns
    -------
    lic : list
        Indices of landings.

    """
    lic = []

    # Stop 10 frames early so the force[step + 10] check stays in range
    for step in range(len(force)-10):
        if force[step] == 0 and force[step + 1] >= fThresh and force[step + 10] > landThresh:
            if len(lic) == 0:
                lic.append(step)
            elif step > lic[-1] + minLandSep:
                lic.append(step)

    return lic


def findTakeoffs(force, fThresh):
    """
    This function calculates the takeoffs using a heuristic. The force must
    remain at 0 for 10 frames after takeoff so that brief drops in force
    during the contact are not counted as takeoffs.

    Parameters
    ----------
    force : numpy array
        vertical force from force plate (values below fThresh set to 0).
    fThresh : int
        Value force has to be greater than to count as a takeoff/landing

    Returns
    -------
    lto : list
        indices of takeoffs obtained from force data. Takeoffs here mean
        the moment a force signal was > a threshold and then goes to 0

    """
    lto = []

    # Stop 10 frames early so the force[step + 10] check stays in range
    for step in range(len(force)-10):
        if force[step] >= fThresh and force[step + 1] == 0 and force[step + 5] == 0 and force[step + 10] == 0:
            lto.append(step + 1)

    return lto


def pairLandingsTakeoffs(landings, takeoffs):
    """
    Pair each landing with the first takeoff that occurs after it. A landing
    is only kept if that takeoff occurs before the next landing; otherwise the
    contact was not cleanly detected and is skipped.

    Parameters
    ----------
    landings : list
        landing indices from findLandings
    takeoffs : list
        takeoff indices from findTakeoffs

    Returns
    -------
    goodLand : list
        landing indices with a matching takeoff
    goodTO : list
        takeoff indices matched to goodLand

    """
    goodLand = []
    goodTO = []

    for jj in range(len(landings)):
        laterTO = [to for to in takeoffs if to > landings[jj]]
        if len(laterTO) == 0:
            continue

        # The next landing (or end of trial) bounds where the takeoff can be
        if jj < len(landings)-1:
            nextLand = landings[jj+1]
        else:
            nextLand = np.inf

        if laterTO[0] < nextLand:
            goodLand.append(landings[jj])
            goodTO.append(laterTO[0])

    return [goodLand, goodTO]


def delimitTrial(inputDF, FName):
    """
    This function uses ginput to delimit the start and end of a trial.
    You will need to indicate on the plot when to start/end the trial.
    The selection is saved as a TrialSeg.npy file and re-used on later runs.
    You must use tkinter or plotting outside the console to use this function

    Parameters
    ----------
    inputDF : dataframe
        DF containing all desired output variables.
    FName : str
        file name, used to save/load the trial segmentation

    Returns
    -------
    outputDat : dataframe
        subset to the beginning and end of jumps.

    """
    segFile = fPath + FName + 'TrialSeg.npy'

    if os.path.exists(segFile):
        trial_segment_old = np.load(segFile, allow_pickle=True)
        trialStart = int(np.floor(trial_segment_old[1][0,0]))
        trialEnd = int(np.floor(trial_segment_old[1][1,0]))
        outputDat = inputDF.iloc[trialStart:trialEnd,:]
        outputDat = outputDat.reset_index(drop=True)

    else:
        fig, ax = plt.subplots()

        totForce = inputDF.FP1_GRF_Z + inputDF.FP2_GRF_Z + inputDF.FP3_GRF_Z + inputDF.FP4_GRF_Z
        print('Select a point on the plot to represent the beginning & end of trial where Y-value is near 0')

        ax.plot(totForce, label='Total Force')
        fig.legend()
        pts = np.asarray(plt.ginput(2, timeout=-1))
        plt.close()

        trialStart = int(np.floor(pts[0,0]))
        trialEnd = int(np.floor(pts[1,0]))
        outputDat = inputDF.iloc[trialStart:trialEnd,:]
        outputDat = outputDat.reset_index(drop=True)

        trial_segment = np.array([FName, pts], dtype=object)
        np.save(segFile, trial_segment)

    return outputDat


def powILM(Fz, Vz_COM, Fy, Vy_COM, Fx, Vx_COM):
    """
    This function finds COM power using the individual limb method

    Parameters
    ----------
    Fz : numpy array
        vertical force from forceplate [N]
    Vz_COM : numpy array
        vertical COM velocity [m/s]
    Fy : numpy array
        a/p force from forceplate [N]
    Vy_COM : numpy array
        a/p COM velocity [m/s]
    Fx : numpy array
        medial/lateral force from forceplate [N]
    Vx_COM : numpy array
        medial/lateral COM velocity [m/s]

    Returns
    -------
    pw : numpy array
        COM power [W]

    """
    pw = (Fz * Vz_COM) + (Fy * Vy_COM) + (Fx * Vx_COM)
    return pw


def findWork(signal, frequency):
    """
    Integrate a power signal to find work

    Parameters
    ----------
    signal : numpy array
        power [W]
    frequency : float
        frequency data was collected [Hz]

    Returns
    -------
    Work : float
        work [J]

    """
    Work = integrate.trapezoid(signal, dx=1/frequency)
    return Work


def COMwk(totF_Z, totF_Y, totF_X, mass, landings, takeoffs, frequency):
    """
    Finds COM power and work for each contact using the individual limb
    method. The COM acceleration (GRF/mass, minus gravity vertically) is
    integrated over each contact to get COM velocity. The integration
    constant is unknown, so the mean velocity over the contact is removed
    (assumes the average COM velocity over the contact is ~0).

    Parameters
    ----------
    totF_Z : numpy array
        total vertical force for task [N]
    totF_Y : numpy array
        total a/p force for task [N]
    totF_X : numpy array
        total m/l force for task [N]
    mass : float
        mass of subject [kg]
    landings : list
        landing indices
    takeoffs : list
        takeoff indices paired with landings
    frequency : float
        sampling frequency [Hz]

    Returns
    -------
    PosWk : list
        positive (concentric) COM work for each contact [J]
    NegWk : list
        negative (eccentric) COM work for each contact [J]
    pwr : list
        time-continuous COM power for each contact [W]
    pkPwr : list
        peak COM power for each contact [W]

    """
    acc_z = (totF_Z/mass) - 9.81
    acc_y = totF_Y/mass
    acc_x = totF_X/mass

    # Preallocate
    pwr = []
    pkPwr = []
    PosWk = []
    NegWk = []

    for jj in range(len(landings)):
        LL = landings[jj]; TO = takeoffs[jj]

        velo_z = integrate.cumulative_trapezoid(acc_z[LL:TO], dx=1/frequency)
        velo_z = velo_z - np.mean(velo_z)
        velo_y = integrate.cumulative_trapezoid(acc_y[LL:TO], dx=1/frequency)
        velo_y = velo_y - np.mean(velo_y)
        velo_x = integrate.cumulative_trapezoid(acc_x[LL:TO], dx=1/frequency)
        velo_x = velo_x - np.mean(velo_x)

        # Note: cumulative_trapezoid returns one less sample, so the forces
        # are trimmed by one frame to match
        dum = powILM(totF_Z[LL:TO-1], velo_z, totF_Y[LL:TO-1], velo_y, totF_X[LL:TO-1], velo_x)
        pwr.append(dum)
        pkPwr.append(np.max(dum))

        # Define positive and negative portions of power
        pos_pwr = np.where(dum > 0, dum, 0)
        neg_pwr = np.where(dum < 0, dum, 0)

        PosWk.append(findWork(pos_pwr, frequency))
        NegWk.append(findWork(neg_pwr, frequency))

    return [PosWk, NegWk, pwr, pkPwr]


def windowNaNcheck(signal, start, stop):
    """
    Check whether a landing window of a joint signal contains NaN (e.g. lost
    markers). Used to return NaN for a metric rather than a peak computed
    from missing data.

    Parameters
    ----------
    signal : numpy array
        time-continuous joint signal
    start : int
        landing index
    stop : int
        takeoff index

    Returns
    -------
    bool
        True if the window contains any NaN

    """
    dum = signal[start:stop]
    return bool(np.isnan(dum).any())


# ______________________________________________________________________________
# Preallocate variables
subName = []
tmpConfig = []
movements = []
order = []

CT = []
impulseZ = []
impulseX = []
peakGRFz = []
peakGRFx = []

peakPFmom = []
peakINVmom = []
peakEVmom = []
peakEVvel = []

peakKneeEXTmom = []
peakKneeADDmom = []
peakKneeABDmom = []
kneeABDrom = []
kneeFLEXrom = []

peakHipADD = []
HipFrontROM = []

eccWork = []
conWork = []
peakPower = []

for ii in range(0,len(entries)):
    try:
        fName = entries[ii]
        print('Processing:', fName)

        ## Parse file name into subject and configuration
        tmpSub = fName.split(sep="_")[0]
        config = fName.split(sep="_")[1]
        tmpMove = fName.split(sep="_")[2]
        forder = fName.split(sep="_")[3][0]

        # A trial rejected in a previous run is skipped. Checked before the
        # trial is delimited so a rejected trial does not ask for clicks. The
        # file is still there to open and look at: the recorded decision
        # governs, not the folder
        priorDecision = decisions.get(fName, '')
        if priorDecision == 'bad' and data_check != 2:
            print('Previously excluded, skipping: ' + fName)
            continue

        # Read data and the header (sampling rate and subject mass)
        dat = pd.read_csv(fPath+fName, sep='\t', skiprows=8, header=0)
        descr = pd.read_csv(fPath+fName, sep='\t', nrows=5, header=None, skiprows=[2])
        frequency = float(descr.iloc[2,0])
        mass = float(descr.iloc[4,0])

        # Only fill missing force values: joint NaNs are kept so the landing
        # window checks below can catch missing kinematics/kinetics
        grfCols = [col for col in dat.columns if 'GRF' in col]
        dat[grfCols] = dat[grfCols].fillna(0)

        #______________________________________________________________________
        # Trial Segmentation
        dat = delimitTrial(dat, fName)

        #______________________________________________________________________
        # Select the force plate(s) for the movement
        if tmpMove.lower() == 'skater':
            # The skater lands on one plate only (FP3 or FP4, depending on the
            # direction of the trial), so the plate that saw the larger
            # vertical force is the landing plate
            maxFP3 = np.max(np.abs(dat.FP3_GRF_Z))
            maxFP4 = np.max(np.abs(dat.FP4_GRF_Z))
            if maxFP3 > maxFP4:
                forcePlate = 'FP3'
            else:
                forcePlate = 'FP4'

            forceZ = np.array(dat[forcePlate + '_GRF_Z'])
            forceX = np.array(dat[forcePlate + '_GRF_X'])

            # Only the one plate is loaded, so it is also the total force for
            # COM work
            totForce_z = np.array(dat[forcePlate + '_GRF_Z'])
            totForce_y = np.array(dat[forcePlate + '_GRF_Y'])
            totForce_x = np.array(dat[forcePlate + '_GRF_X'])

            # The m/l force direction depends on which way the subject is
            # jumping. Flip it so the dominant (propulsive) m/l force is
            # positive and peakGRF_X/impulse_X are comparable across trials
            if abs(np.min(forceX)) > abs(np.max(forceX)):
                forceX = forceX * -1

        elif tmpMove.lower() == 'dl':
            # Landing leg is on FP1; the other leg lands on FP2
            forcePlate = 'FP1'
            forceZ = np.array(dat.FP1_GRF_Z)
            forceX = np.array(dat.FP1_GRF_X)

            # Total force from both plates for COM work
            totForce_z = np.array(dat.FP1_GRF_Z + dat.FP2_GRF_Z)
            totForce_y = np.array(dat.FP1_GRF_Y + dat.FP2_GRF_Y)
            totForce_x = np.array(dat.FP1_GRF_X + dat.FP2_GRF_X)

        else:
            print('This movement is not included in this analysis: ' + fName)
            continue

        # Landing plate vertical force is thresholded for event detection
        forceZ[forceZ<fThresh] = 0

        #______________________________________________________________________
        # Find the landings and takeoffs of the FP
        landings = findLandings(forceZ, fThresh, landThresh, minLandSep)
        takeoffs = findTakeoffs(forceZ, fThresh)
        [landings, takeoffs] = pairLandingsTakeoffs(landings, takeoffs)

        if len(landings) == 0:
            print('No landings detected, skipping: ' + fName)
            if data_check >= 1 and (priorDecision == '' or data_check == 2):
                saveProcessingDecision(fPath, scriptName, fName, 'bad',
                                       Subject=tmpSub, Config=config,
                                       reason='no landings detected')
            continue

        [PosWk, NegWk, pwr, pkPwr] = COMwk(totForce_z, totForce_y, totForce_x, mass, landings, takeoffs, frequency)

        # Joint signals as arrays for windowing
        ankPFmom = np.array(dat.RAnkleMoment_Sagittal)
        ankIEmom = np.array(dat.RAnkleMoment_Frontal)
        ankIEvel = np.array(dat.RAnkleAngVel_Frontal)
        kFEmom = np.array(dat.RKneeMoment_Sagittal)
        kAbAdmom = np.array(dat.RKneeMoment_Frontal)
        kFEang = np.array(dat.RKneeAngle_Sagittal)
        kAbAdang = np.array(dat.RKneeAngle_Frontal)
        hipAbAdmom = np.array(dat.RHipMoment_Frontal)
        hipAbAdang = np.array(dat.RHipAngle_Frontal)

        #______________________________________________________________________
        # Data quality check
        answer = True # if data check is off.
        if priorDecision == 'good' and data_check == 1:
            print('Previously accepted, not asking again: ' + fName)
        elif data_check >= 1:
            plt.figure(1010)
            plt.subplot(2,2,1)
            plt.plot(forceZ)
            plt.plot(landings, forceZ[landings], 'go', label='Landings')
            plt.plot(takeoffs, forceZ[np.array(takeoffs)-1], 'ro', label='Takeoffs')
            plt.ylabel('Force [N]')
            plt.title(tmpMove + ' Vertical Force (' + forcePlate + ')')
            plt.legend()
            plt.subplot(2,2,2)
            plt.plot(kFEmom)
            for jj in range(len(landings)):
                plt.axvspan(landings[jj], takeoffs[jj], color='lightgray', alpha=0.5)
            plt.ylabel('Moment [Nm]')
            plt.title('Knee Flex/Ex Moment')
            plt.ylim([-200,200])
            plt.subplot(2,2,3)
            plt.plot(kAbAdmom)
            for jj in range(len(landings)):
                plt.axvspan(landings[jj], takeoffs[jj], color='lightgray', alpha=0.5)
            plt.ylabel('Moment [Nm]')
            plt.title('Knee AB/AD Moment')
            plt.ylim([-200,200])
            plt.subplot(2,2,4)
            for jj in range(len(pwr)):
                plt.plot(pwr[jj])
            plt.ylabel('Power [W]')
            plt.xlabel('Frames from landing')
            plt.title('COM Power')
            plt.tight_layout()

            # Drawn before the dialog opens, so the window does not come up
            # blank behind the question.
            plt.show(block = False)
            plt.pause(0.1)

            answer = messagebox.askyesno("Question","Is data clean?")
            plt.close('all')

        # Record the decision straight away, inside the loop, so a run that
        # fails later keeps every decision made so far. Nothing is recorded
        # when the data check is off, since nobody looked at the trial
        if data_check >= 1 and (priorDecision == '' or data_check == 2):
            if answer == False:
                print('Adding file to bad file list')
                saveProcessingDecision(fPath, scriptName, fName, 'bad',
                                       Subject=tmpSub, Config=config,
                                       reason='rejected at the data check')
            else:
                saveProcessingDecision(fPath, scriptName, fName, 'good',
                                       Subject=tmpSub, Config=config)

        if answer == True:
            print('Estimating point estimates')

            for jj in range(len(landings)):
                try:
                    LL = landings[jj]; TO = takeoffs[jj]

                    # Half of contact time used to approximate the start of propulsion
                    halfCT = round((TO - LL)/2)

                    #___________________________________________________________
                    # GRF metrics: compute all values first so a failure does
                    # not leave the output lists with different lengths
                    tmpCT = (TO - LL)/frequency
                    tmpImpZ = np.sum(forceZ[LL:TO])/frequency
                    tmpImpX = np.sum(forceX[LL:TO])/frequency
                    tmpPkGRFz = np.max(forceZ[LL+halfCT:TO]) # peak propulsive vertical force
                    tmpPkGRFx = np.max(forceX[LL+halfCT:TO]) # peak propulsive m/l force

                    #___________________________________________________________
                    # Ankle
                    if windowNaNcheck(ankPFmom, LL, TO):
                        tmpPkPF = np.nan
                    else:
                        tmpPkPF = np.min(ankPFmom[LL:TO])*-1

                    if windowNaNcheck(ankIEmom, LL, TO):
                        tmpPkINV = np.nan; tmpPkEV = np.nan
                    else:
                        tmpPkINV = np.max(ankIEmom[LL:TO]); tmpPkEV = np.min(ankIEmom[LL:TO])

                    if windowNaNcheck(ankIEvel, LL, TO):
                        tmpPkEVvel = np.nan
                    else:
                        tmpPkEVvel = np.min(ankIEvel[LL:TO])*-1

                    #___________________________________________________________
                    # Knee
                    if windowNaNcheck(kFEmom, LL, TO):
                        tmpPkKEXT = np.nan
                    else:
                        tmpPkKEXT = np.max(kFEmom[LL:TO])

                    # Note: these are INTERNAL moments, so the peak internal
                    # adduction moment is the peak external abduction moment
                    if windowNaNcheck(kAbAdmom, LL, TO):
                        tmpPkKADD = np.nan; tmpPkKABD = np.nan
                    else:
                        tmpPkKADD = np.max(kAbAdmom[LL:TO]); tmpPkKABD = np.min(kAbAdmom[LL:TO])

                    if windowNaNcheck(kAbAdang, LL, TO):
                        tmpKABDrom = np.nan
                    else:
                        tmpKABDrom = np.max(kAbAdang[LL:TO]) - np.min(kAbAdang[LL:TO])

                    if windowNaNcheck(kFEang, LL, TO):
                        tmpKFLEXrom = np.nan
                    else:
                        tmpKFLEXrom = np.max(kFEang[LL:TO]) - np.min(kFEang[LL:TO])

                    #___________________________________________________________
                    # Hip
                    if windowNaNcheck(hipAbAdmom, LL, TO):
                        tmpPkHipADD = np.nan
                    else:
                        tmpPkHipADD = np.min(hipAbAdmom[LL:TO])

                    if windowNaNcheck(hipAbAdang, LL, TO):
                        tmpHipROM = np.nan
                    else:
                        tmpHipROM = np.max(hipAbAdang[LL:TO]) - np.min(hipAbAdang[LL:TO])

                    #___________________________________________________________
                    # Append outcomes
                    CT.append(tmpCT)
                    impulseZ.append(tmpImpZ)
                    impulseX.append(tmpImpX)
                    peakGRFz.append(tmpPkGRFz)
                    peakGRFx.append(tmpPkGRFx)

                    peakPFmom.append(tmpPkPF)
                    peakINVmom.append(tmpPkINV)
                    peakEVmom.append(tmpPkEV)
                    peakEVvel.append(tmpPkEVvel)

                    peakKneeEXTmom.append(tmpPkKEXT)
                    peakKneeADDmom.append(tmpPkKADD)
                    peakKneeABDmom.append(tmpPkKABD)
                    kneeABDrom.append(tmpKABDrom)
                    kneeFLEXrom.append(tmpKFLEXrom)

                    peakHipADD.append(tmpPkHipADD)
                    HipFrontROM.append(tmpHipROM)

                    eccWork.append(abs(NegWk[jj]))
                    conWork.append(PosWk[jj])
                    peakPower.append(pkPwr[jj])

                    subName.append(tmpSub)
                    tmpConfig.append(config)
                    movements.append(tmpMove)
                    order.append(forder)

                except:
                    print(LL, fName)

    except:
        # Note: a processing error is not recorded as a data-quality decision,
        # so the trial is asked about again once the error is fixed
        print('Error processing:', entries[ii])


outcomes = pd.DataFrame({'Subject':list(subName), 'Config':list(tmpConfig), 'Order':list(order), 'Movement':list(movements),
                         'CT':list(CT), 'impulse_Z':list(impulseZ), 'impulse_X':list(impulseX),
                         'peakGRF_Z':list(peakGRFz), 'peakGRF_X':list(peakGRFx),
                         'peakPFmom':list(peakPFmom), 'peakINVmom':list(peakINVmom), 'peakEVmom':list(peakEVmom), 'peakEVvel':list(peakEVvel),
                         'peakKneeEXTmom':list(peakKneeEXTmom), 'PeakKneeADMoment':list(peakKneeADDmom), 'PeakKneeABMoment':list(peakKneeABDmom),
                         'kneeABDrom':list(kneeABDrom), 'kneeFLEXrom':list(kneeFLEXrom),
                         'peakHipADDmom':list(peakHipADD), 'hipABDrom':list(HipFrontROM),
                         'eccWork':list(eccWork), 'conWork':list(conWork), 'peakPower':list(peakPower)})


if save_on == 1 and data_check < 2:
    # Note: written fresh each run, never appended. Appending duplicates
    # every row when a study is re-processed after more data is collected.
    outcomes.to_csv(fPath + '0_CompiledSkateDLData.csv',header=True,index=False)
